"""What the review board asks about players of the same level."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.analyzed import FakeHumanModel
from tests.test_engine import save_game

PGN = '[White "Alice"]\n\n1. e4 d5 2. exd5 Qxd5 *'


@pytest.fixture
def humans(chesscom, tmp_path):
    """An app with a human model that expects each move in 31% of games, because of the pawns on e4 and d5."""
    settings = Settings(_env_file=None, database_path=str(tmp_path / "test.db"))
    model = FakeHumanModel(0.31, d5=4.0, e4=3.0, a1=0.4, h1=-1.0)
    with TestClient(create_app(settings, httpx.MockTransport(chesscom), human_model=model)) as client:
        save_game(client, PGN)
        yield client


def test_the_board_gets_the_prediction_and_the_squares(humans):
    result = humans.get("/api/games/game-1/moves/3/human").json()

    assert result["played_prob"] == 0.31
    assert (result["top_san"], result["top_uci"], result["top_prob"]) == ("exd5", "e4d5", 0.44)
    assert result["heat"] == {"d5": 1.0, "e4": 0.75, "a1": 0.1}
    assert result["top_squares"] == ["d5", "e4"]
    assert result["is_unusual"] is False
    assert result["rating_used"] > result["rating"], "a Lichess rating is higher than the same Chess.com rating"


@pytest.mark.parametrize("ply", [0, 5])
def test_a_move_that_does_not_exist_is_refused(humans, ply):
    assert humans.get(f"/api/games/game-1/moves/{ply}/human").status_code == 404


def test_the_app_says_whether_it_has_a_human_model(humans, api):
    assert humans.get("/api/features").json() == {"human_model": True}
    assert api.get("/api/features").json() == {"human_model": False}


def test_without_a_human_model_the_board_gets_nothing(api):
    save_game(api, PGN)
    response = api.get("/api/games/game-1/moves/3/human")

    assert response.status_code == 404
    assert "MAIA_ENABLED" in response.json()["detail"]
