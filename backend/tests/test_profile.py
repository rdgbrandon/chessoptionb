"""The statistics of a profile, counted by hand for a few made-up games."""

import pytest

from app.analysis.classify import Classification
from app.analysis.profile import PlayedGame, build_profile, opening_family
from app.analysis.records import MoveRecord
from app.analysis.weaknesses import Weakness
from app.schemas import GameListItem


def move(classification="best", ep_loss=0.0, phase="middlegame", low=False, weaknesses=(), piece="pawn") -> MoveRecord:
    return MoveRecord(
        ply=1,
        piece=piece,
        classification=Classification(classification),
        phase=phase,
        ep_loss=ep_loss,
        low_on_time=low,
        weaknesses=list(weaknesses),
    )


def played(number: int, moves: list[MoveRecord], outcome="win", **changes) -> PlayedGame:
    fields = {
        "id": f"game-{number}", "side": "white", "rating": 1200 + number, "opponent": "Bob", "opponent_rating": 1200,
        "outcome": outcome, "reason": "resigned", "time_class": "blitz", "time_control": "300",
        "end_time": 1_700_000_000 + number, "opening": "Sicilian Defense Open Variation",
    }
    return PlayedGame(GameListItem(**fields | changes), moves)


BLUNDER = move("blunder", 0.4, weaknesses=[Weakness.HANGING_PIECE])


@pytest.fixture
def profile():
    return build_profile(
        "alice",
        [
            # Newest first, as they come from the database.
            played(4, [move(), BLUNDER, BLUNDER], "loss", side="black"),
            played(3, [move("mistake", 0.1, "endgame", low=True), move(phase="endgame")], "draw"),
            played(2, [move("forced"), move()], "win", time_class="rapid", opening=None),
            played(1, [move("book", phase="opening"), BLUNDER], "win", opening="Sicilian Defense Closed"),
        ],
    )


def test_results(profile):
    results = profile.results
    assert (results.games, results.wins, results.draws, results.losses) == (4, 2, 1, 1)
    assert results.score_pct == 62, "2.5 of 4 points"
    assert (profile.first_game, profile.last_game) == (1_700_000_001, 1_700_000_004)


def test_forced_moves_do_not_count(profile):
    assert profile.moves.moves == 8
    assert (profile.moves.errors, profile.moves.blunders) == (4, 3)
    assert (profile.moves.error_pct, profile.moves.blunder_pct) == (50.0, 37.5)
    assert profile.blunders_per_game == 0.8
    assert profile.moves.points_lost_per_100 == pytest.approx(16.2)


def test_groups_start_with_the_largest(profile):
    assert [(row.name, row.games) for row in profile.by_color] == [("white", 3), ("black", 1)]
    assert [(row.name, row.games) for row in profile.by_time_class] == [("blitz", 3), ("rapid", 1)]
    assert [(row.name, row.side, row.games) for row in profile.by_opening] == [
        ("Sicilian Defense", "white", 2), ("Unknown opening", "white", 1), ("Sicilian Defense", "black", 1),
    ]


def test_phases_and_clock(profile):
    assert [(row.phase, row.moves, row.errors) for row in profile.by_phase] == [
        ("opening", 1, 0), ("middlegame", 5, 3), ("endgame", 2, 1),
    ]
    assert (profile.clock.low.moves, profile.clock.low.errors) == (1, 1)
    assert (profile.clock.other.moves, profile.clock.other.errors) == (7, 3)


def test_weaknesses(profile):
    [hanging] = profile.weaknesses
    assert (hanging.weakness, hanging.count, hanging.games, hanging.points_lost) == (Weakness.HANGING_PIECE, 3, 2, 1.2)
    assert profile.errors_explained == 3


def test_rating_trend_runs_from_old_to_new(profile):
    blitz, rapid = profile.ratings
    assert ([point.rating for point in blitz.points], blitz.change) == ([1201, 1203, 1204], 3)
    assert (len(rapid.points), rapid.change) == (1, 0)


def test_no_games_no_profile():
    assert build_profile("alice", []) is None


def test_games_without_a_clock():
    daily = build_profile("alice", [played(1, [move(low=None), move("blunder", 0.3, low=None)])])
    assert daily.clock is None


@pytest.mark.parametrize(
    ("name", "family"),
    [
        ("Sicilian Defense Smith Morra Gambit Declined Push Variation", "Sicilian Defense"),
        ("Queens Gambit Declined Orthodox Defense", "Queens Gambit Declined"),
        ("Italian Game Two Knights Defense", "Italian Game"),
        ("Modern Defense with 1 e4", "Modern Defense"),
        ("Nimzowitsch Larsen Attack Classical Variation", "Nimzowitsch Larsen Attack"),
        ("Ruy Lopez", "Ruy Lopez"),
        ("Undefined", "Unknown opening"),
        (None, "Unknown opening"),
    ],
)
def test_opening_family(name, family):
    assert opening_family(name) == family
