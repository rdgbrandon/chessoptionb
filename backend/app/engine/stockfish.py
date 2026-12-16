"""A small pool of Stockfish processes with a per-position cache in SQLite."""

import asyncio
import logging
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager

import chess
import chess.engine
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import Engine
from sqlmodel import Session

from app.config import Settings
from app.db import EngineResult, store

log = logging.getLogger("uvicorn.error")

# Long enough for sacrifice detection and for the lines shown to the player.
MAX_PV_PLIES = 10


class EngineUnavailable(Exception):
    """Stockfish could not run. The message can be shown to the user."""


class Line(BaseModel):
    """One engine line. Scores are from the point of view of the side to move."""

    cp: int | None = None
    # Moves until mate: positive when the side to move mates, 0 when it is already mated.
    mate: int | None = None
    pv: list[str] = []


LINES = TypeAdapter(list[Line])


def finished_game(board: chess.Board) -> list[Line] | None:
    """The result of a position where the game is over, which needs no engine."""
    if board.is_checkmate():
        return [Line(mate=0)]
    if (
        board.is_stalemate()
        or board.is_insufficient_material()
        or board.is_repetition(3)
        or board.is_fifty_moves()
    ):
        return [Line(cp=0)]
    return None


class EnginePool:
    """Runs at most `engine_pool_size` searches at once. Processes start on first use."""

    def __init__(self, settings: Settings, database: Engine):
        self._settings = settings
        self._database = database
        self._limit = chess.engine.Limit(time=settings.engine_time_per_move, depth=settings.engine_depth)
        self._slots = asyncio.Semaphore(settings.engine_pool_size)
        self._idle: list[chess.engine.UciProtocol] = []

    async def analyse_position(self, board: chess.Board) -> list[Line]:
        """The best lines in this position, best first."""
        if finished := finished_game(board):
            return finished

        key = (board.fen(), self._settings.engine_depth, self._settings.engine_multipv)
        with Session(self._database) as session:
            if cached := session.get(EngineResult, key):
                return LINES.validate_json(cached.lines)

        async with self._engine() as engine:
            # Only the position is sent, not the game, so a cached result fits any game that reaches it.
            infos = await engine.analyse(
                chess.Board(board.fen()), self._limit, multipv=self._settings.engine_multipv
            )
        lines = [
            Line(
                cp=info["score"].relative.score(),
                mate=info["score"].relative.mate(),
                pv=[move.uci() for move in info["pv"][:MAX_PV_PLIES]],
            )
            for info in infos
        ]
        fen, depth, multipv = key
        with Session(self._database) as session:
            store(session, EngineResult(fen=fen, depth=depth, multipv=multipv, lines=LINES.dump_json(lines).decode()))
        return lines

    async def analyse_game(
        self, positions: Sequence[chess.Board], in_background: bool = False
    ) -> AsyncIterator[tuple[int, list[Line]]]:
        """Analyze all positions and yield (index, lines) as each one finishes.

        Work `in_background` never queues more positions than there are engines, so somebody who opens a game in
        the meantime does not have to wait for it.
        """
        queue = asyncio.Semaphore(self._settings.engine_pool_size if in_background else len(positions))

        async def analyse(index: int) -> tuple[int, list[Line]]:
            async with queue:
                return index, await self.analyse_position(positions[index])

        tasks = [asyncio.create_task(analyse(index)) for index in range(len(positions))]
        try:
            for finished in asyncio.as_completed(tasks):
                yield await finished
        finally:
            # Reached early when the viewer leaves: stop work nobody is waiting for.
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def close(self) -> None:
        for engine in self._idle:
            try:
                await asyncio.wait_for(engine.quit(), timeout=2)
            except (chess.engine.EngineError, TimeoutError):
                log.warning("A Stockfish process did not quit cleanly.")
        self._idle.clear()

    @asynccontextmanager
    async def _engine(self) -> AsyncIterator[chess.engine.UciProtocol]:
        async with self._slots:
            engine = self._idle.pop() if self._idle else await self._start()
            try:
                yield engine
            except chess.engine.EngineError as error:
                # A crashed process is not returned to the pool; the next search starts a new one.
                log.error("Stockfish failed: %r", error)
                raise EngineUnavailable("Stockfish stopped unexpectedly. Try the analysis again.") from error
            except asyncio.CancelledError:
                self._idle.append(engine)
                raise
            else:
                self._idle.append(engine)

    async def _start(self) -> chess.engine.UciProtocol:
        path = self._settings.stockfish_path
        try:
            _, engine = await chess.engine.popen_uci(path)
        except (OSError, chess.engine.EngineError) as error:
            log.error("Could not start Stockfish at %s: %r", path, error)
            raise EngineUnavailable(
                f"Stockfish could not be started from “{path}”. Install it and set STOCKFISH_PATH in .env."
            ) from error
        return engine
