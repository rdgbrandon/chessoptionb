import pytest
from tests.conftest import make_raw_game

from app.chesscom.client import BASE_URL
from app.chesscom.games import opening_name, to_game
from app.schemas import GameListItem

ARCHIVES = "/player/alice/games/archives"


def month(name: str) -> str:
    return f"/player/alice/games/{name}"


@pytest.mark.parametrize(
    ("slug", "name"),
    [
        ("Sicilian-Defense-Open-2...d6-3.d4", "Sicilian Defense Open"),
        ("Closed-Sicilian-Defense-Fianchetto-Variation...5.Nge2-e6-6.O-O-Nge7",
         "Closed Sicilian Defense Fianchetto Variation"),
        ("Giuoco-Piano-Game-4.c3", "Giuoco Piano Game"),
        ("Modern-Defense-with-1-e4...2.d4-Bg7", "Modern Defense with 1 e4"),
        ("Undefined", "Undefined"),
    ],
)
def test_opening_name_drops_the_moves(slug, name):
    assert opening_name(f"https://www.chess.com/openings/{slug}") == name


def test_opening_name_may_be_missing():
    assert opening_name(None) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"rules": "chess960"},
        {"pgn": '[Event "Live Chess"]\n[Result "1-0"]\n\n1-0\n'},
        {"pgn": ""},
    ],
)
def test_unreviewable_games_are_dropped(changes):
    assert to_game(make_raw_game(**changes)) is None


def test_game_without_a_pgn_field_is_dropped():
    raw = make_raw_game()
    del raw["pgn"]
    assert to_game(raw) is None


@pytest.mark.parametrize(
    ("white", "black", "username", "outcome", "reason"),
    [
        ("win", "checkmated", "ALICE", "win", "checkmated"),
        ("win", "checkmated", "bob", "loss", "checkmated"),
        ("timeout", "win", "alice", "loss", "timeout"),
        ("stalemate", "stalemate", "bob", "draw", "stalemate"),
        ("timevsinsufficient", "timevsinsufficient", "alice", "draw", "timevsinsufficient"),
    ],
)
def test_outcome_is_told_from_the_players_side(white, black, username, outcome, reason):
    raw = make_raw_game()
    raw["white"]["result"], raw["black"]["result"] = white, black

    item = GameListItem.for_player(to_game(raw), username)

    assert (item.outcome, item.reason) == (outcome, reason)


def test_list_shows_the_opponent_and_both_ratings(api, chesscom):
    chesscom.add(ARCHIVES, {"archives": [BASE_URL + month("2026/12")]})
    chesscom.add(month("2026/12"), {"games": [make_raw_game()]})

    games = api.get("/api/players/Alice/games").json()

    assert games == [
        {
            "id": "game-1",
            "side": "white",
            "rating": 1240,
            "opponent": "Bob",
            "opponent_rating": 1198,
            "outcome": "win",
            "reason": "resigned",
            "time_class": "blitz",
            "time_control": "300",
            "end_time": 1_700_000_001,
            "opening": "Kings Pawn Opening",
        }
    ]


def test_list_takes_the_newest_games_across_months(api, chesscom):
    chesscom.add(ARCHIVES, {"archives": [BASE_URL + month(m) for m in ("2026/10", "2026/11", "2026/12")]})
    chesscom.add(month("2026/11"), {"games": [make_raw_game(n) for n in range(1, 31)]})
    chesscom.add(month("2026/12"), {"games": [make_raw_game(31), make_raw_game(32, rules="chess960")]})

    games = api.get("/api/players/alice/games").json()

    assert [game["id"] for game in games] == ["game-31"] + [f"game-{n}" for n in range(30, 11, -1)]
    assert month("2026/10") not in chesscom.paths(), "older months are not needed"


def test_player_without_games_gets_an_empty_list(api, chesscom):
    chesscom.add(ARCHIVES, {"archives": []})

    response = api.get("/api/players/alice/games")

    assert (response.status_code, response.json()) == (200, [])


def test_listed_game_can_be_opened(api, chesscom):
    chesscom.add(ARCHIVES, {"archives": [BASE_URL + month("2026/12")]})
    chesscom.add(month("2026/12"), {"games": [make_raw_game()]})
    api.get("/api/players/alice/games")

    game = api.get("/api/games/game-1").json()

    assert game["pgn"] == make_raw_game()["pgn"]
    assert game["opening"] == "Kings Pawn Opening"


def test_unknown_game_explains_what_to_do(api):
    response = api.get("/api/games/nope")

    assert response.status_code == 404
    assert "game list" in response.json()["detail"]
