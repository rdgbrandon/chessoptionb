from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient

from app.chesscom.client import BASE_URL
from app.config import Settings
from app.main import create_app


class FakeChessCom:
    """Serves canned API responses and records every request."""

    def __init__(self):
        self.responses: dict[str, object] = {}
        self.requests: list[httpx.Request] = []

    def add(self, path: str, response: object):
        """`response` is a JSON body, or a function from request to httpx.Response."""
        self.responses[path] = response

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.responses.get(str(request.url).removeprefix(BASE_URL))
        if response is None:
            return httpx.Response(404, json={"code": 0, "message": "not found"})
        return response(request) if isinstance(response, Callable) else httpx.Response(200, json=response)

    def paths(self) -> list[str]:
        return [str(request.url).removeprefix(BASE_URL) for request in self.requests]


def make_raw_game(number: int = 1, **changes) -> dict:
    """An archive entry shaped like the live API's, won by white (Alice)."""
    game = {
        "uuid": f"game-{number}",
        "url": f"https://www.chess.com/game/live/{number}",
        "pgn": '[Event "Live Chess"]\n\n1. e4 {[%clk 0:04:59.9]} 1... e5 {[%clk 0:04:58]} 1-0\n',
        "rules": "chess",
        "time_class": "blitz",
        "time_control": "300",
        "end_time": 1_700_000_000 + number,
        "eco": "https://www.chess.com/openings/Kings-Pawn-Opening-1...e5",
        "white": {"username": "Alice", "rating": 1240, "result": "win"},
        "black": {"username": "Bob", "rating": 1198, "result": "resigned"},
    }
    return game | changes


@pytest.fixture
def chesscom():
    return FakeChessCom()


@pytest.fixture
def api(chesscom, tmp_path):
    settings = Settings(_env_file=None, database_path=str(tmp_path / "test.db"))
    with TestClient(create_app(settings, httpx.MockTransport(chesscom))) as client:
        yield client
