"""Profiles are built in the background from recorded engine results, and every finished game is kept."""

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.analysis.profile import build_profile
from app.analysis.review import game_positions
from app.chesscom.client import BASE_URL, ChessComClient
from app.config import Settings
from app.db import CachedResponse, EngineResult, GameRecord
from app.engine.stockfish import LINES, EngineUnavailable
from app.main import create_app
from app.profiles import Profiles, Progress
from tests.conftest import make_raw_game
from tests.test_coach import ScriptedModel, database  # noqa: F401
from tests.test_engine import read_events
from tests.test_review import GAMES

NAMES = ("rapid_594", "opera", "century")
ARCHIVES = "/player/alice/games/archives"
MONTH = "/player/alice/games/2023/11"


def offer_games(chesscom, *names: str) -> None:
    """Alice has played these games with White, the first one most recently."""
    games = [make_raw_game(number, pgn=GAMES[name]["pgn"]) for number, name in enumerate(reversed(names), start=1)]
    chesscom.add(ARCHIVES, {"archives": [f"{BASE_URL}{MONTH}"]})
    chesscom.add(MONTH, {"games": games})


def remember_lines(client: TestClient, *names: str) -> None:
    with Session(client.app.state.database) as session:
        for name in names:
            for board, lines in zip(game_positions(GAMES[name]["pgn"]), GAMES[name]["lines"]):
                session.merge(EngineResult(fen=board.fen(), depth=18, multipv=3, lines=json.dumps(lines)))
        session.commit()


@pytest.fixture
def app(chesscom, tmp_path):
    """The whole app with a scripted model and three games that need no Stockfish."""
    settings = Settings(_env_file=None, database_path=str(tmp_path / "test.db"), stockfish_path="missing")
    model = ScriptedModel(["You lost 0 of your last 3 games. ", "Enjoy your games!"])
    with TestClient(create_app(settings, httpx.MockTransport(chesscom), model)) as client:
        offer_games(chesscom, *NAMES)
        remember_lines(client, *NAMES)
        yield client


def profile_events(client: TestClient, name: str = "Alice") -> list[tuple[str, dict]]:
    return read_events(client.post(f"/api/players/{name}/profile").text)


def test_the_profile_grows_game_by_game(app):
    events = profile_events(app)

    # The first step comes before the games are known, so that an earlier profile is shown at once.
    progress = [data for name, data in events if name == "progress"]
    assert (progress[0], progress[-1]) == ({"done": 0, "total": 0}, {"done": 3, "total": 3})
    profiles = [data for name, data in events if name == "profile"]
    sizes = [profile["results"]["games"] for profile in profiles]
    assert sizes == sorted(sizes) and sizes[0] < sizes[-1] == 3
    assert events[-1] == ("done", {})
    final = profiles[-1]
    assert (final["username"], final["results"]["wins"]) == ("alice", 3)
    assert final["moves"]["moves"] > 60
    assert final["weaknesses"], "a 594-rated player left something hanging"


def test_games_are_analyzed_only_once(app):
    first = profile_events(app)
    with Session(app.app.state.database) as session:
        for result in session.exec(select(EngineResult)):
            session.delete(result)
        session.commit()

    again = profile_events(app)

    assert again[-2:] == first[-2:]
    assert again[-1] == ("done", {})


def test_records_of_older_rules_are_not_used(app):
    profile_events(app)
    with Session(app.app.state.database) as session:
        for record in session.exec(select(GameRecord)):
            session.delete(record)
            session.add(GameRecord(game_id=record.game_id, side=record.side, version=0, moves=record.moves))
        session.commit()

    assert app.post("/api/players/alice/study-plan", json={}).status_code == 404


def test_the_study_plan_needs_a_profile(app):
    assert app.post("/api/players/alice/study-plan", json={}).status_code == 404

    profile_events(app)

    assert read_events(app.post("/api/players/ALICE/study-plan", json={}).text) == [
        ("text", {"text": "You lost 0 of your last 3 games. "}),
        ("text", {"text": "Enjoy your games!"}),
        ("done", {}),
    ]


def test_an_unknown_player_is_explained(app):
    name, data = profile_events(app, "nobody")[-1]

    assert name == "error"
    assert "nobody" in data["detail"]


def test_a_player_without_games_has_no_profile(app, chesscom):
    chesscom.add("/player/newcomer/games/archives", {"archives": []})

    events = profile_events(app, "newcomer")

    assert {name for name, _ in events} == {"progress", "done"}
    assert events[-1] == ("done", {})


def test_without_stockfish_the_finished_games_are_still_shown(app):
    with Session(app.app.state.database) as session:
        for board in game_positions(GAMES["century"]["pgn"])[20:]:
            session.delete(session.get(EngineResult, (board.fen(), 18, 3)))
        session.commit()

    events = profile_events(app)

    assert events[-1][0] == "error"
    assert "STOCKFISH_PATH" in events[-1][1]["detail"]
    assert events[-2][1]["results"]["games"] == 2


class SlowEngines:
    """Answers when it is told to, and counts how many games it was asked for."""

    def __init__(self):
        self.may_go_on = asyncio.Event()
        self.games = 0
        self.error: Exception | None = None

    async def analyse_game(self, positions, at_once=None):
        assert at_once, "reviews that somebody is waiting for go first"
        self.games += 1
        await self.may_go_on.wait()
        if self.error:
            raise self.error
        recorded = next(game for game in GAMES.values() if len(game["lines"]) == len(positions))
        for index, lines in enumerate(recorded["lines"]):
            yield index, LINES.validate_python(lines)


def run_job(chesscom, database, scenario):  # noqa: F811
    """Runs `scenario(profiles, engines)` with one game to analyze."""

    async def run():
        offer_games(chesscom, "opera")
        async with httpx.AsyncClient(transport=httpx.MockTransport(chesscom), base_url=BASE_URL) as http:
            engines = SlowEngines()
            profiles = Profiles(ChessComClient(http, database), engines, database, games=50)
            await asyncio.wait_for(scenario(profiles, engines), timeout=10)
            await profiles.close()

    asyncio.run(run())


async def all_steps(profiles: Profiles, name: str) -> list[Progress]:
    return [step async for step in profiles.follow(name)]


def test_two_viewers_share_one_job(chesscom, database):  # noqa: F811
    async def scenario(profiles, engines):
        viewers = [asyncio.create_task(all_steps(profiles, name)) for name in ("alice", "Alice")]
        while not engines.games:
            await asyncio.sleep(0.01)
        engines.may_go_on.set()
        for steps in await asyncio.gather(*viewers):
            assert steps[-1] == Progress(1, 1, finished=True)
        assert engines.games == 1

    run_job(chesscom, database, scenario)


def test_the_work_goes_on_when_the_viewer_leaves(chesscom, database):  # noqa: F811
    async def scenario(profiles, engines):
        viewer = profiles.follow("alice")
        async for step in viewer:
            if step.total:
                break
        await viewer.aclose()
        engines.may_go_on.set()
        while not profiles.load("alice"):
            await asyncio.sleep(0.01)
        assert engines.games == 1

    run_job(chesscom, database, scenario)


@pytest.mark.parametrize(
    ("error", "message"),
    [(EngineUnavailable("No Stockfish."), "No Stockfish."), (ValueError("secret detail"), "could not be finished")],
)
def test_after_an_error_the_next_visit_tries_again(chesscom, database, error, message):  # noqa: F811
    async def scenario(profiles, engines):
        engines.may_go_on.set()
        engines.error = error
        [*_, failed] = await all_steps(profiles, "alice")
        assert failed.finished
        assert message in failed.error
        assert "secret" not in failed.error

        engines.error = None
        assert (await all_steps(profiles, "alice"))[-1] == Progress(1, 1, finished=True)

    run_job(chesscom, database, scenario)


def test_no_games_no_statistics():
    assert build_profile("alice", []) is None


def run_history(chesscom, database, names, scenario, games=1):  # noqa: F811
    """Runs `scenario(profiles, engines)` for a profile of `games` games and a history of all of `names`."""

    async def run():
        offer_games(chesscom, *names)
        async with httpx.AsyncClient(transport=httpx.MockTransport(chesscom), base_url=BASE_URL) as http:
            engines = SlowEngines()
            engines.may_go_on.set()
            profiles = Profiles(ChessComClient(http, database), engines, database, games=games, history=500)
            await asyncio.wait_for(scenario(profiles, engines), timeout=10)
            await profiles.close()

    asyncio.run(run())


async def finish_learning(profiles: Profiles, name: str = "alice") -> None:
    while profiles.learning(name):
        await asyncio.sleep(0.01)


def test_after_the_profile_the_coach_learns_from_older_games(chesscom, database):  # noqa: F811
    async def scenario(profiles, engines):
        assert not profiles.remembered("alice")
        await all_steps(profiles, "alice")
        assert profiles.remembered("Alice").all_time.results.games == 1
        assert profiles.learning("alice")

        await finish_learning(profiles)

        assert engines.games == 3, "the first one was not analyzed again"
        assert profiles.remembered("alice").all_time.results.games == 3
        assert profiles.load("alice").results.games == 1, "the profile page keeps to the latest games"

    run_history(chesscom, database, NAMES, scenario)


def test_a_known_player_is_followed_without_a_visit_to_the_profile(chesscom, database):  # noqa: F811
    async def scenario(profiles, engines):
        profiles.catch_up("alice")
        assert not profiles._jobs, "nobody asked to learn about this player"
        await all_steps(profiles, "alice")
        await finish_learning(profiles)

        offer_games(chesscom, "rapid_594", "opera")
        with Session(database) as session:
            for cached in session.exec(select(CachedResponse)):
                cached.fetched_at = 0
            session.commit()
        profiles.catch_up("Alice")
        while profiles.remembered("alice").all_time.results.games < 2:
            await asyncio.sleep(0.01)

    run_history(chesscom, database, ["opera"], scenario)


def test_an_error_in_the_history_leaves_the_profile_alone(chesscom, database):  # noqa: F811
    async def scenario(profiles, engines):
        [*_, finished] = await all_steps(profiles, "alice")
        engines.error = EngineUnavailable("No Stockfish.")
        await finish_learning(profiles)

        assert finished.error is None
        assert profiles.remembered("alice").all_time.results.games == 1
        assert profiles._studies["alice"].progress.error == "No Stockfish."

    run_history(chesscom, database, NAMES, scenario)
