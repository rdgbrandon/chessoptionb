import asyncio
import json
import shutil

import chess
import pytest
from sqlmodel import Session

from app.config import Settings, get_settings
from app.db import EngineResult, create_database
from app.engine.stockfish import EnginePool, Line, finished_game
from tests.conftest import make_raw_game
from tests.test_review import GAMES

from app.analysis.review import game_positions
from app.chesscom.games import to_game


def read_events(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.strip().split("\n\n"):
        name, data = block.split("\n")
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def save_game(api, pgn: str) -> None:
    with Session(api.app.state.database) as session:
        session.merge(to_game(make_raw_game(pgn=pgn)))
        session.commit()


def test_analysis_streams_progress_and_then_the_review(api):
    """Runs without Stockfish: every position is already in the engine cache."""
    game = GAMES["opera"]
    save_game(api, game["pgn"])
    with Session(api.app.state.database) as session:
        for board, lines in zip(game_positions(game["pgn"]), game["lines"]):
            session.merge(EngineResult(fen=board.fen(), depth=18, multipv=3, lines=json.dumps(lines)))
        session.commit()

    response = api.post("/api/games/game-1/analyze")

    assert response.headers["content-type"].startswith("text/event-stream")
    events = read_events(response.text)
    assert events[0] == ("progress", {"done": 0, "total": 33})
    assert events[-2] == ("progress", {"done": 33, "total": 33})
    name, review = events[-1]
    assert name == "review"
    assert len(review["moves"]) == 33
    assert review["moves"][-1]["classification"] == "great"


def test_missing_stockfish_is_explained(api):
    save_game(api, "1. e4 e5 *")

    name, data = read_events(api.post("/api/games/game-1/analyze").text)[-1]

    assert name == "error"
    assert "STOCKFISH_PATH" in data["detail"]


def test_unknown_game_is_a_404(api):
    assert api.post("/api/games/nope/analyze").status_code == 404


@pytest.mark.parametrize(
    ("moves", "line"),
    [
        ("f3 e5 g4 Qh4#", Line(mate=0)),
        ("Nf3 Nf6 Ng1 Ng8 Nf3 Nf6 Ng1 Ng8", Line(cp=0)),  # threefold repetition
        ("e4 e5", None),
    ],
)
def test_finished_games_need_no_engine(moves, line):
    board = chess.Board()
    for san in moves.split():
        board.push_san(san)
    assert finished_game(board) == (line and [line])


@pytest.mark.skipif(not shutil.which(get_settings().stockfish_path), reason="Stockfish is not installed")
def test_real_engine(tmp_path):
    """Finds a mate, caches it, and stays usable after a viewer leaves halfway."""

    async def scenario():
        settings = Settings(
            _env_file=None, stockfish_path=get_settings().stockfish_path, engine_time_per_move=0.1, engine_pool_size=2
        )
        database = create_database(tmp_path / "engine.db")
        pool = EnginePool(settings, database)
        mate_in_one = chess.Board("6k1/5ppp/8/8/8/8/8/3RK3 w - - 0 1")

        lines = await pool.analyse_position(mate_in_one)
        assert (lines[0].mate, lines[0].pv) == (1, ["d1d8"])
        assert len(lines) == 3

        abandoned = pool.analyse_game(game_positions(GAMES["century"]["pgn"]))
        await anext(abandoned)
        await abandoned.aclose()
        await asyncio.wait_for(pool.analyse_position(chess.Board()), timeout=5)
        await pool.close()

        offline = EnginePool(settings.model_copy(update={"stockfish_path": "missing"}), database)
        assert await offline.analyse_position(mate_in_one) == lines, "served from the cache"
        database.dispose()

    asyncio.run(scenario())


def test_background_work_leaves_room_for_reviews(tmp_path):
    """It asks for as many positions at a time as there are engines, not for the whole game."""

    class CountingPool(EnginePool):
        busy = most = 0

        async def analyse_position(self, board):
            self.busy += 1
            self.most = max(self.most, self.busy)
            await asyncio.sleep(0)
            self.busy -= 1
            return [Line(cp=0)]

    async def most_at_once(in_background: bool) -> int:
        pool = CountingPool(Settings(_env_file=None, engine_pool_size=2), database)
        positions = game_positions(GAMES["opera"]["pgn"])
        assert len([index async for index, _ in pool.analyse_game(positions, in_background)]) == len(positions)
        return pool.most

    database = create_database(tmp_path / "engine.db")
    assert asyncio.run(most_at_once(in_background=True)) == 2
    assert asyncio.run(most_at_once(in_background=False)) == 34
    database.dispose()
