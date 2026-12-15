"""The coach's endpoints, with recorded engine results and a scripted model."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.analysis.review import game_positions
from app.config import Settings
from app.db import EngineResult
from app.main import create_app
from tests.test_coach import ScriptedModel
from tests.test_engine import read_events, save_game
from tests.test_review import GAMES


@pytest.fixture
def coached(chesscom, tmp_path):
    """An app whose model gives the answers in `model`, with one fully analyzed game."""
    model = ScriptedModel(["Your bishop on f4 was in danger. ", "Instead, dxe5 was better."])
    settings = Settings(_env_file=None, database_path=str(tmp_path / "test.db"))
    with TestClient(create_app(settings, httpx.MockTransport(chesscom), model)) as client:
        game = GAMES["rapid_594"]
        save_game(client, game["pgn"])
        with Session(client.app.state.database) as session:
            for board, lines in zip(game_positions(game["pgn"]), game["lines"]):
                session.merge(EngineResult(fen=board.fen(), depth=18, multipv=3, lines=json.dumps(lines)))
            session.commit()
        yield client


def test_explain_streams_the_answer(coached):
    response = coached.post("/api/games/game-1/moves/19/explain", json={"side": "white"})

    assert response.headers["content-type"].startswith("text/event-stream")
    assert read_events(response.text) == [
        ("text", {"text": "Your bishop on f4 was in danger. "}),
        ("text", {"text": "Instead, dxe5 was better."}),
        ("done", {}),
    ]


def test_summary_streams_key_moments_first(coached):
    events = read_events(coached.post("/api/games/game-1/summary", json={"side": "white"}).text)

    assert [name for name, _ in events] == ["moments", "text", "text", "done"]
    assert [moment["san"] for moment in events[0][1]] == ["Nd5", "Nxe5", "c3", "cxd4", "Be2"]


def test_chat_answers_the_last_turn(coached):
    body = {"side": "white", "ply": 19, "turns": [{"role": "user", "content": "Why was that bad?"}]}

    events = read_events(coached.post("/api/games/game-1/chat", json=body).text)

    assert [name for name, _ in events] == ["text", "text", "done"]


@pytest.mark.parametrize(
    ("path", "body", "status"),
    [
        ("moves/0/explain", {"side": "white"}, 404),
        ("moves/95/explain", {"side": "white"}, 404),
        ("moves/19/explain", {"side": "green"}, 422),
        ("chat", {"side": "white", "ply": 95, "turns": [{"role": "user", "content": "Why?"}]}, 404),
        ("chat", {"side": "white", "ply": 1, "turns": []}, 422),
        ("chat", {"side": "white", "ply": 1, "turns": [{"role": "assistant", "content": "Hi."}]}, 422),
        ("chat", {"side": "white", "ply": 1, "turns": [{"role": "user", "content": ""}]}, 422),
    ],
)
def test_bad_requests_are_refused(coached, path, body, status):
    assert coached.post(f"/api/games/game-1/{path}", json=body).status_code == status


def test_without_stockfish_the_coach_says_so(api):
    save_game(api, "1. e4 e5 *")

    [(name, data)] = read_events(api.post("/api/games/game-1/summary", json={"side": "white"}).text)

    assert name == "error"
    assert "STOCKFISH_PATH" in data["detail"]
