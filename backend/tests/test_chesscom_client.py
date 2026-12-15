import httpx
import pytest

from app.chesscom import client as client_module
from app.chesscom.client import CACHE_TTL_S, user_agent

PROFILE = {"username": "alice", "avatar": "https://images.example/alice.png"}
STATS = {"chess_blitz": {"last": {"rating": 1240}}, "chess_rapid": {"best": {"rating": 1300}}, "tactics": {}}


@pytest.fixture
def sleeps(monkeypatch):
    """Record back-off delays instead of waiting."""
    delays = []

    async def sleep(seconds):
        delays.append(seconds)

    monkeypatch.setattr(client_module.asyncio, "sleep", sleep)
    return delays


@pytest.fixture
def clock(monkeypatch):
    now = {"time": 1_000_000.0}
    monkeypatch.setattr(client_module.time, "time", lambda: now["time"])
    return now


def test_player_summary_has_only_ratings_that_exist(api, chesscom):
    chesscom.add("/player/alice", PROFILE)
    chesscom.add("/player/alice/stats", STATS)

    assert api.get("/api/players/Alice").json() == {
        "username": "alice",
        "avatar": "https://images.example/alice.png",
        "ratings": {"blitz": 1240},
    }


def test_unknown_player_is_a_clear_404(api):
    response = api.get("/api/players/nobody-here/games")

    assert response.status_code == 404
    assert response.json()["detail"] == 'There is no Chess.com player named "nobody-here". Check the spelling.'


@pytest.mark.parametrize("username", ["a b", "x", "caf%C3%A9", "..%5Cstats"])
def test_impossible_username_never_reaches_chesscom(api, chesscom, username):
    assert api.get(f"/api/players/{username}").status_code == 404
    assert chesscom.requests == []


def test_fresh_responses_come_from_the_cache(api, chesscom, clock):
    chesscom.add("/player/alice", PROFILE)
    chesscom.add("/player/alice/stats", STATS)

    api.get("/api/players/alice")
    clock["time"] += CACHE_TTL_S - 1
    api.get("/api/players/ALICE")

    assert chesscom.paths() == ["/player/alice", "/player/alice/stats"]


def test_stale_response_is_revalidated_with_its_etag(api, chesscom, clock):
    def archives(request):
        if request.headers.get("If-None-Match") == 'W/"v1"':
            return httpx.Response(304)
        return httpx.Response(200, json={"archives": []}, headers={"ETag": 'W/"v1"'})

    chesscom.add("/player/alice/games/archives", archives)
    api.get("/api/players/alice/games")
    clock["time"] += CACHE_TTL_S + 1

    assert api.get("/api/players/alice/games").json() == []
    assert api.get("/api/players/alice/games").json() == []
    assert len(chesscom.requests) == 2, "a 304 renews the cached copy"


def test_rate_limit_is_retried_after_a_pause(api, chesscom, sleeps):
    answers = iter([
        httpx.Response(429, headers={"Retry-After": "7"}),
        httpx.Response(429),
        httpx.Response(200, json={"archives": []}),
    ])
    chesscom.add("/player/alice/games/archives", lambda _: next(answers))

    assert api.get("/api/players/alice/games").status_code == 200
    assert sleeps == [7, 2]


def test_lasting_rate_limit_gives_up_with_a_message(api, chesscom, sleeps):
    chesscom.add("/player/alice/games/archives", lambda _: httpx.Response(429))

    response = api.get("/api/players/alice/games")

    assert response.status_code == 502
    assert "limiting requests" in response.json()["detail"]
    assert len(chesscom.requests) == 4


def test_network_failure_is_reported(api, chesscom):
    def fail(request):
        raise httpx.ConnectError("offline", request=request)

    chesscom.add("/player/alice", fail)
    response = api.get("/api/players/alice")

    assert response.status_code == 502
    assert "could not be reached" in response.json()["detail"]


def test_outage_falls_back_to_the_cached_copy(api, chesscom, clock):
    chesscom.add("/player/alice/games/archives", {"archives": []})
    api.get("/api/players/alice/games")
    clock["time"] += CACHE_TTL_S + 1
    chesscom.add("/player/alice/games/archives", lambda _: httpx.Response(503))

    assert api.get("/api/players/alice/games").status_code == 200


def test_placeholder_contact_is_not_sent(api, chesscom):
    api.get("/api/players/alice")

    assert chesscom.requests[0].headers["User-Agent"] == "chess-coach/0.1"
    assert user_agent("chess-coach/0.1 (contact: me@site.test)") == "chess-coach/0.1 (contact: me@site.test)"
