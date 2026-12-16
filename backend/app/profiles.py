"""Builds player profiles in the background and keeps what each game contributes.

A profile takes minutes the first time. The work goes on when nobody is
watching, and every finished game is stored, so it also survives a restart.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from sqlalchemy import Engine
from sqlmodel import Session, desc, func, or_, select

from app.analysis.openings import book_positions
from app.analysis.profile import PlayedGame, Profile, build_profile
from app.analysis.records import RECORDS, RULES_VERSION, MoveRecord, record_moves
from app.analysis.review import game_positions
from app.chesscom.client import ChessComClient, ChessComError
from app.chesscom.games import recent_games
from app.db import Game, GameRecord, store
from app.engine.stockfish import EnginePool, EngineUnavailable
from app.schemas import GameListItem

log = logging.getLogger("uvicorn.error")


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
    def __init__(self, client: ChessComClient, engines: EnginePool, database: Engine, games: int):
        self._client = client
        self._engines = engines
        self._database = database
        self._games = games
        self._jobs: dict[str, _Job] = {}

    async def follow(self, username: str) -> AsyncIterator[Progress]:
        """Bring the profile up to date and yield every step. Joins the work if it is already going on."""
        name = username.lower()
        job = self._jobs.get(name)
        if not job or job.progress.finished:
            job = self._jobs[name] = _Job()
            job.task = asyncio.create_task(self._run(name, job))
        seen = None
        while not (seen and seen.finished):
            async with job.news:
                await job.news.wait_for(lambda: job.progress is not seen)
                seen = job.progress
            yield seen

    def load(self, username: str) -> Profile | None:
        """The profile from the games that are analyzed so far."""
        name = username.lower()
        with Session(self._database) as session:
            games = session.exec(
                select(Game)
                .where(or_(func.lower(Game.white_name) == name, func.lower(Game.black_name) == name))
                .order_by(desc(Game.end_time))
                .limit(self._games)
            ).all()
            played = []
            for game in games:
                item = GameListItem.for_player(game, name)
                if (moves := _load_record(session, item)) is not None:
                    played.append(PlayedGame(item, moves))
        return build_profile(name, played)

    async def close(self) -> None:
        tasks = [job.task for job in self._jobs.values() if job.task]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _run(self, name: str, job: _Job) -> None:
        try:
            games = await recent_games(self._client, name, self._games)
            with Session(self._database) as session:
                store(session, *games)
            for done, game in enumerate(games):
                await job.report(Progress(done, len(games)))
                await self._record(game, name)
            await job.report(Progress(len(games), len(games), finished=True))
        except (ChessComError, EngineUnavailable) as error:
            await self._stop(job, str(error))
        except Exception:
            log.exception("The profile of %s could not be finished.", name)
            await self._stop(job, "The profile could not be finished. Try again; the games analyzed so far are kept.")

    async def _stop(self, job: _Job, reason: str) -> None:
        await job.report(Progress(job.progress.done, job.progress.total, finished=True, error=reason))

    async def _record(self, game: Game, name: str) -> None:
        """Analyze a game, unless that has been done before."""
        item = GameListItem.for_player(game, name)
        with Session(self._database) as session:
            if _load_record(session, item) is not None:
                return
        positions = game_positions(game.pgn)
        lines = [[] for _ in positions]
        async for index, result in self._engines.analyse_game(positions, in_background=True):
            lines[index] = result
        await asyncio.to_thread(book_positions)
        moves = await asyncio.to_thread(record_moves, game, positions, lines, item.side == "white")
        with Session(self._database) as session:
            record = GameRecord(
                game_id=item.id, side=item.side, version=RULES_VERSION, moves=RECORDS.dump_json(moves).decode()
            )
            store(session, record)


def _load_record(session: Session, item: GameListItem) -> list[MoveRecord] | None:
    record = session.get(GameRecord, (item.id, item.side, RULES_VERSION))
    return RECORDS.validate_json(record.moves) if record else None
