"""Choosing a coach, and what the coach knows from the player's history, through the whole app."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.coach.personas import PRESETS_BY_ID
from app.coach.providers.base import ProviderError
from app.config import Settings
from app.main import create_app
from app.profiles import LearnedSoFar
from tests.test_coach import ScriptedModel
from tests.test_engine import read_events
from tests.test_personas import SAILOR, WANTED, draft
from tests.test_profiles import NAMES, offer_games, profile_events, remember_lines

GAME = "game-3"  # "rapid_594", see `offer_games`.
EXPLANATION = ["Your bishop on f4 was in danger. ", "Instead, dxe5 was better."]


@pytest.fixture
def start(chesscom, tmp_path):
    """Starts the whole app with prepared answers of the model, and three games of Alice that need no Stockfish."""
    clients = []

    def start(*answers, history=0) -> TestClient:
        settings = Settings(
            _env_file=None, database_path=str(tmp_path / "test.db"), stockfish_path="missing", history_games=history
        )
        client = TestClient(create_app(settings, httpx.MockTransport(chesscom), ScriptedModel(*answers)))
        client.__enter__()
        clients.append(client)
        offer_games(chesscom, *NAMES)
        remember_lines(client, *NAMES)
        return client

    yield start
    for client in clients:
        client.__exit__(None, None, None)


def prompts_of(client: TestClient) -> list[str]:
    """Everything the model was sent, one text per request."""
    requests = client.app.state.coach._provider.requests
    return ["\n".join(message.content for message in request) for request in requests]


def create(client: TestClient) -> dict:
    return client.post("/api/coaches", json={"description": WANTED}).json()["coach"]


def test_everybody_sees_the_presets_and_only_their_own_coaches(start):
    client = start(draft())
    mine = create(client)

    assert [coach["id"] for coach in client.get("/api/coaches").json()] == list(PRESETS_BY_ID)
    found = client.get("/api/coaches", params={"own": [mine["id"], "gone"]}).json()
    assert [coach["id"] for coach in found] == [*PRESETS_BY_ID, mine["id"]]


def test_a_coach_is_changed_by_hand(start):
    client = start(draft())
    mine = create(client)

    changed = client.put(f"/api/coaches/{mine['id']}", json=SAILOR | {"name": "Skipper", "humor": "light"}).json()

    assert (changed["name"], changed["humor"], changed["id"], changed["source_prompt"]) == ("Skipper", "light", mine["id"], WANTED)
    assert client.get("/api/coaches", params={"own": mine["id"]}).json()[-1] == changed


def test_a_coach_is_made_again_under_the_same_id(start):
    client = start(draft(), draft(name="Old Barnacle"))
    mine = create(client)

    again = client.post("/api/coaches", json={"description": WANTED, "replaces": mine["id"]}).json()["coach"]

    assert (again["id"], again["name"]) == (mine["id"], "Old Barnacle")


@pytest.mark.parametrize(
    ("method", "path", "body", "status"),
    [
        ("PUT", "/api/coaches/otis", SAILOR, 403),
        ("PUT", "/api/coaches/unknown", SAILOR, 404),
        ("PUT", "/api/coaches/unknown", {"name": "Only a name"}, 422),
        ("POST", "/api/coaches", {"description": "x"}, 422),
        ("POST", "/api/coaches", {"description": "a naked coach"}, 422),
        ("POST", "/api/coaches", {"description": WANTED, "replaces": "otis"}, 403),
        ("POST", "/api/coaches", {"description": WANTED}, 503),
        ("POST", f"/api/games/{GAME}/moves/19/explain", {"side": "white", "coach": "unknown"}, 404),
        ("POST", "/api/players/alice/study-plan", {"coach": "unknown"}, 404),
        ("GET", "/api/players/alice/puzzles/hanging_piece", None, 404),
        ("GET", "/api/players/alice/puzzles/unknown", None, 422),
    ],
)
def test_bad_requests_are_refused(start, method, path, body, status):
    client = start(ProviderError("No model."))
    client.get("/api/players/alice/games")

    assert client.request(method, path, json=body).status_code == status


def test_every_coach_explains_the_same_facts_and_keeps_their_own_notes(start):
    client = start(EXPLANATION, EXPLANATION)
    client.get("/api/players/alice/games")

    def explain(coach):
        response = client.post(f"/api/games/{GAME}/moves/19/explain", json={"side": "white", "coach": coach})
        return read_events(response.text)

    for coach in ("maren", "ilka", "maren", "ilka"):
        assert explain(coach)[-1] == ("done", {})

    maren, ilka = prompts_of(client)  # Two, because every answer is asked for only once.
    assert "Coach Ilka" in ilka and "Coach Ilka" not in maren
    facts = [text[text.index("FACTS") : text.index("TASK")] for text in (maren, ilka)]
    assert facts[0] == facts[1]


def test_the_coach_remembers_the_player(start):
    client = start(EXPLANATION, EXPLANATION)
    client.get("/api/players/alice/games")
    explain = f"/api/games/{GAME}/moves/19/explain"
    client.post(explain, json={"side": "white"})

    profile_events(client)
    client.post(explain, json={"side": "white"})

    stranger, known = prompts_of(client)
    assert "other games" not in stranger.split("FACTS")[0]
    assert "In your last 3 games, you won 3, drew 0 and lost 0." in known


def test_the_opponent_is_a_stranger(start):
    client = start(["Your opponent's bishop on f4 was in danger."])
    profile_events(client)

    client.post(f"/api/games/{GAME}/moves/19/explain", json={"side": "black"})

    assert "your last 3 games" not in prompts_of(client)[0]


def test_what_the_coach_has_learned(start):
    client = start()
    nothing = LearnedSoFar.model_validate(client.get("/api/players/alice/history").json())
    assert (nothing.games, nothing.is_learning, nothing.model) == (0, False, None)

    profile_events(client)

    learned = LearnedSoFar.model_validate(client.get("/api/players/Alice/history").json())
    assert (learned.games, learned.total, learned.is_learning) == (3, 3, False)
    assert learned.model.all_time.results.games == 3


def test_own_mistakes_become_puzzles(start):
    client = start()
    profile_events(client)
    model = client.get("/api/players/alice/history").json()["model"]
    weakness = next(name for name, examples in model["examples"].items() if examples)

    [puzzle, *_] = client.get(f"/api/players/alice/puzzles/{weakness}").json()

    assert (puzzle["side"], puzzle["opponent"], puzzle["weakness"]) == ("white", "Bob", weakness)
    assert puzzle["played_san"] != puzzle["best_san"]

    def attempt(move):
        return client.post(f"/api/games/{puzzle['game_id']}/moves/{puzzle['ply']}/try", json={"move": move})

    assert attempt(puzzle["line"][0]).json() == {"san": puzzle["best_san"], "verdict": "best"}
    assert attempt("a1a1").status_code == 422
    assert attempt("Nf3").status_code == 422


def test_the_played_mistake_is_wrong(start):
    client = start()
    client.get("/api/players/alice/games")

    def attempt(move, ply=19):
        return client.post(f"/api/games/{GAME}/moves/{ply}/try", json={"move": move})

    assert attempt("c3d5").json() == {"san": "Nd5", "verdict": "wrong"}
    assert attempt("d4e5").json()["verdict"] == "best"
    assert attempt("c3d5", ply=500).status_code == 404
    # A position that was never analyzed, and no Stockfish here.
    assert attempt("a2a3").status_code == 503


def test_a_coach_without_a_game_still_plans(start):
    client = start(["You won 3 of your last 3 games. ", "Enjoy your games!"])
    profile_events(client)

    events = read_events(client.post("/api/players/alice/study-plan", json={"coach": "otis"}).text)

    assert events[-1] == ("done", {})
    assert "Coach Otis" in prompts_of(client)[0]


def test_the_app_names_the_language_model(start):
    expected = {"provider": "scripted", "model": "test", "is_ready": True}
    assert start().get("/api/features").json()["language_model"] == expected


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/coaches", {"description": WANTED}),
        ("/api/players/alice/study-plan", {}),
        (f"/api/games/{GAME}/summary", {"side": "white"}),
        (f"/api/games/{GAME}/moves/3/explain", {"side": "white"}),
        (f"/api/games/{GAME}/chat", {"side": "white", "ply": 3, "turns": [{"role": "user", "content": "Why?"}]}),
    ],
)
def test_a_site_can_switch_the_coach_off_in_some_countries(start, path, body):
    client = start(draft(), draft())
    client.app.state.blocked_countries = {"ES", "FR"}

    refused = client.post(path, json=body, headers={"x-vercel-ip-country": "ES"})
    assert refused.status_code == 403 and "not available in your country" in refused.json()["detail"]
    for headers in ({"x-vercel-ip-country": "US"}, {}):
        # The games are not imported here, so some of these requests end with a 404.
        assert client.post(path, json=body, headers=headers).status_code in (200, 404)


def test_the_blocked_countries_come_from_the_settings(chesscom, tmp_path):
    settings = Settings(_env_file=None, database_path=str(tmp_path / "test.db"), coach_blocked_countries="es, FR")
    with TestClient(create_app(settings, httpx.MockTransport(chesscom), ScriptedModel())) as client:
        assert client.app.state.blocked_countries == {"ES", "FR"}
