"""Learns from a player's games in the background and keeps what each game contributes.

First the latest games, for the profile page. That takes minutes. Then, one
player after the other and with a single engine, the older ones, so that the
coach knows the player's habits. The work goes on when nobody is watching, and
every finished game is stored, so it also survives a restart.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel
from sqlalchemy import Engine
from sqlmodel import Session, desc, func, or_, select

from app.analysis.openings import book_positions
from app.analysis.player_model import PlayerModel, build_player_model
from app.analysis.profile import PlayedGame, Profile, build_profile
from app.analysis.records import RECORDS, RULES_VERSION, MoveRecord, record_moves
from app.analysis.review import game_positions
from app.chesscom.client import ChessComClient, ChessComError
from app.chesscom.games import recent_games
from app.db import Game, GameRecord, PlayerMemory, store
from app.engine.stockfish import EnginePool, EngineUnavailable
from app.schemas import GameListItem

log = logging.getLogger("uvicorn.error")

# The coach's knowledge is brought up to date after this many new games.
BATCH = 25


class LearnedSoFar(BaseModel):
    """What the coach knows from the player's history. While it is learning, `total` is how many games it will be."""

    games: int
    total: int
    is_learning: bool
    model: PlayerModel | None


@dataclass(frozen=True)
class Progress:
    """Games done so far. `error` is set if the work had to stop."""

    done: int = 0
    total: int = 0
    finished: bool = False
    error: str | None = None


@dataclass
class _Job:
    progress: Progress = Progress()
    news: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task | None = None

    async def report(self, progress: Progress) -> None:
        async with self.news:
            self.progress = progress
            self.news.notify_all()


class Profiles:
    def __init__(
        self,
        client: ChessComClient,
        engines: EnginePool,
        database: Engine,
        games: int,
        history: int = 0,
        engine_pool_size: int = 2,
    ):
        self._client = client
        self._engines = engines
        self._database = database
        self._games = games
        self._history = history
        self._pool_size = engine_pool_size
        self._jobs: dict[str, _Job] = {}
        # Work on the older games. Several players wait for each other.
        self._studies: dict[str, _Job] = {}
        self._one_study_at_a_time = asyncio.Lock()

    async def follow(self, username: str) -> AsyncIterator[Progress]:
        """Bring the profile up to date and yield every step. Joins the work if it is already going on."""
        job = self._start(username.lower())
        seen = None
        while not (seen and seen.finished):
            async with job.news:
                await job.news.wait_for(lambda: job.progress is not seen)
                seen = job.progress
            yield seen

    def catch_up(self, username: str) -> None:
        """Learn from the new games of a player the coach already knows, without anybody waiting for it."""
        if self.remembered(username):
            self._start(username.lower())

    def load(self, username: str) -> Profile | None:
        """The profile from the latest games that are analyzed so far."""
        name = username.lower()
        return build_profile(name, self._played(name, self._games))

    def remembered(self, username: str) -> PlayerModel | None:
        """What the coach knows about this player."""
        with Session(self._database) as session:
            memory = session.get(PlayerMemory, (username.lower(), RULES_VERSION))
            return PlayerModel.model_validate_json(memory.data) if memory else None

    def learning(self, username: str) -> Progress | None:
        """How far the work on the older games is. None if it is not going on."""
        study = self._studies.get(username.lower())
        return study.progress if study and not study.progress.finished else None

    async def close(self) -> None:
        tasks = [job.task for job in (*self._jobs.values(), *self._studies.values()) if job.task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _start(self, name: str) -> _Job:
        job = self._jobs.get(name)
        if not job or job.progress.finished:
            job = self._jobs[name] = _Job()
            job.task = asyncio.create_task(self._run(name, job))
        return job

    async def _run(self, name: str, job: _Job) -> None:
        try:
            games = await recent_games(self._client, name, self._games)
            await asyncio.to_thread(self._import, games)
            learned = 0
            for done, game in enumerate(games):
                await job.report(Progress(done, len(games)))
                learned += await self._record(game, name, at_once=self._pool_size)
            if learned or not self.remembered(name):
                await asyncio.to_thread(self._remember, name)
            self._study(name)
            await job.report(Progress(len(games), len(games), finished=True))
        except (ChessComError, EngineUnavailable) as error:
            await _stop(job, str(error))
        except Exception:
            log.exception("The profile of %s could not be finished.", name)
            await _stop(job, "The profile could not be finished. Try again; the games analyzed so far are kept.")

    def _study(self, name: str) -> None:
        if self._history > self._games and not self.learning(name):
            study = self._studies[name] = _Job()
            study.task = asyncio.create_task(self._study_history(name, study))

    async def _study_history(self, name: str, study: _Job) -> None:
        """Learn from the older games, the newest first."""
        try:
            async with self._one_study_at_a_time:
                games = await recent_games(self._client, name, self._history, months=None)
                await asyncio.to_thread(self._import, games)
                learned = 0
                for done, game in enumerate(games):
                    await study.report(Progress(done, len(games)))
                    if await self._record(game, name, at_once=1):
                        learned += 1
                        if learned % BATCH == 0:
                            await asyncio.to_thread(self._remember, name)
                if learned % BATCH:
                    await asyncio.to_thread(self._remember, name)
            await study.report(Progress(len(games), len(games), finished=True))
        except (ChessComError, EngineUnavailable) as error:
            log.warning("Learning from %s's games stopped: %s", name, error)
            await _stop(study, str(error))
        except Exception:
            log.exception("Learning from %s's games stopped.", name)
            await _stop(study, "Learning from the older games stopped. It goes on with the next visit.")

    def _import(self, games: Sequence[Game]) -> None:
        with Session(self._database) as session:
            known = set(session.exec(select(Game.id).where(Game.id.in_([game.id for game in games]))))
            store(session, *(game for game in games if game.id not in known))

    async def _record(self, game: Game, name: str, at_once: int) -> bool:
        """Analyze a game. Returns False if that has been done before."""
        item = GameListItem.for_player(game, name)
        with Session(self._database) as session:
            if session.get(GameRecord, (item.id, item.side, RULES_VERSION)):
                return False
        positions = game_positions(game.pgn)
        lines = [[] for _ in positions]
        async for index, result in self._engines.analyse_game(positions, at_once):
            lines[index] = result
        await asyncio.to_thread(book_positions)
        moves = await asyncio.to_thread(record_moves, game, positions, lines, item.side == "white")
        with Session(self._database) as session:
            record = GameRecord(
                game_id=item.id, side=item.side, version=RULES_VERSION, moves=RECORDS.dump_json(moves).decode()
            )
            store(session, record)
        return True

    def _remember(self, name: str) -> None:
        if model := build_player_model(name, self._played(name, max(self._history, self._games))):
            with Session(self._database) as session:
                store(session, PlayerMemory(username=name, version=RULES_VERSION, data=model.model_dump_json()))

    def _played(self, name: str, limit: int) -> list[PlayedGame]:
        """The player's latest imported games, as far as they are analyzed."""
        with Session(self._database) as session:
            games = session.exec(
                select(Game)
                .where(or_(func.lower(Game.white_name) == name, func.lower(Game.black_name) == name))
                .order_by(desc(Game.end_time))
                .limit(limit)
            ).all()
            items = [GameListItem.for_player(game, name) for game in games]
            return [PlayedGame(item, moves) for item in items if (moves := _load_record(session, item)) is not None]


async def _stop(job: _Job, reason: str) -> None:
    await job.report(Progress(job.progress.done, job.progress.total, finished=True, error=reason))


def _load_record(session: Session, item: GameListItem) -> list[MoveRecord] | None:
    record = session.get(GameRecord, (item.id, item.side, RULES_VERSION))
    return RECORDS.validate_json(record.moves) if record else None
