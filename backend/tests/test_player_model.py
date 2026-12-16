"""What the coach learns from a player's history, with made-up games."""

import pytest

from app.analysis.player_model import MAX_EXAMPLES, build_player_model, trend_of
from app.analysis.weaknesses import Weakness
from app.coach.player_history import _habits, history_of_move, player_summary
from tests.analyzed import analyzed, ply_of
from tests.test_profile import move, played

DAY = 24 * 3600
NOW = 1_700_000_000 + 400 * DAY
QUIET = [move()] * 20 + [move(phase="endgame")] * 15
KNIGHT_LEFT = move("blunder", 0.4, weaknesses=[Weakness.HANGING_PIECE], piece="knight")
FORKED = move("mistake", 0.15, weaknesses=[Weakness.ALLOWED_FORK], piece="king")
PIRC = {"side": "white", "opening": "Pirc Defense Classical"}


def games(number: int, moves, days_ago: int, start=1, **changes):
    return [
        played(index, [*QUIET, *moves], end_time=NOW - days_ago * DAY - index, **changes)
        for index in range(start, start + number)
    ]


def make_model(recent_moves=(), earlier_moves=(KNIGHT_LEFT,), recent=12, earlier=20, **changes):
    return build_player_model(
        "alice",
        [*games(recent, recent_moves, 5, **changes), *games(earlier, earlier_moves, 100, start=100, **changes)],
        now=NOW,
    )


@pytest.mark.parametrize(
    ("before", "now", "trend"),
    [
        ((20, 40), (2, 20), "better"),
        ((20, 40), (18, 20), "worse"),
        ((20, 40), (9, 20), "steady"),
        ((20, 40), (0, 5), None),  # too few games
        ((1, 40), (0, 20), None),  # too rare to tell
    ],
)
def test_a_trend_needs_more_than_chance(before, now, trend):
    assert trend_of(*before, *now) == trend


def test_the_last_30_days_are_compared_with_the_time_before():
    model = make_model()

    assert (model.all_time.results.games, model.recent.results.games) == (32, 12)
    [habit] = model.habits
    assert (habit.count, habit.games, habit.recent_count, habit.trend) == (20, 20, 0, "better")
    assert (habit.typical.piece, habit.typical.phase, habit.typical.count) == ("knight", "middlegame", 20)
    assert [(month.games, month.hanging_per_game) for month in model.months] == [(20, 1.0), (12, 0.0)]


def test_without_recent_games_there_is_no_trend():
    model = make_model(recent=0)

    assert model.recent is None
    assert model.habits[0].trend is None
    assert build_player_model("alice", []) is None


def test_a_mixed_habit_has_no_typical_piece():
    pieces = [move("blunder", 0.4, weaknesses=[Weakness.HANGING_PIECE], piece=piece) for piece in ("rook", "queen", "pawn")]

    assert make_model(earlier_moves=pieces).habits[0].typical is None


def test_examples_are_clear_mistakes_and_the_costliest_come_first():
    slight = move("inaccuracy", 0.06, weaknesses=[Weakness.HANGING_PIECE])
    model = build_player_model(
        "alice",
        [*games(30, [slight], 100), *games(1, [FORKED], 100, start=50), *games(25, [KNIGHT_LEFT], 100, start=60)],
        now=NOW,
    )

    assert len(model.examples[Weakness.HANGING_PIECE]) == MAX_EXAMPLES
    assert {example.game_id for example in model.examples[Weakness.HANGING_PIECE]} <= {f"game-{n}" for n in range(60, 85)}
    assert len(model.examples[Weakness.ALLOWED_FORK]) == 1


def test_the_summary_is_short_and_names_one_change():
    summary = player_summary(make_model())

    assert summary[0] == "In your last 32 games, you won 32, drew 0 and lost 0."
    assert "You left a piece hanging 20 times, in 20 of your last 32 games." in summary
    assert sum("improving" in sentence for sentence in summary) == 1
    assert len(" ".join(summary).split()) < 110, "about 150 tokens"


def test_the_summary_for_a_move_names_no_habits():
    assert not any("hanging" in sentence for sentence in player_summary(make_model(), with_habits=False))


def test_a_mistake_gets_the_habit_it_belongs_to():
    game = analyzed("rapid_594")
    facts = history_of_move(make_model(), game, ply_of(game, "23.Be2"))

    assert facts == [
        "You left a piece hanging 20 times, in 20 of your last 32 games.",
        "All 20 times were knight moves in the middlegame.",
        "You are improving: in the last 30 days, you left a piece hanging 0 times in 12 games.",
    ]


def test_the_coach_raises_their_own_topic_first():
    both = make_model(earlier_moves=[KNIGHT_LEFT, FORKED])
    weaknesses = [Weakness.HANGING_PIECE, Weakness.ALLOWED_FORK]

    assert "hanging" in next(_habits(both, weaknesses, []))
    assert "fork" in next(_habits(both, weaknesses, [Weakness.ALLOWED_FORK]))


def test_a_habit_of_another_kind_is_not_blamed():
    game = analyzed("rapid_594")
    facts = history_of_move(make_model(earlier_moves=[FORKED]), game, ply_of(game, "10.Nd5"))

    assert not any("fork" in fact for fact in facts)


def test_an_opening_move_gets_the_record_of_the_opening():
    game = analyzed("rapid_594")

    assert history_of_move(make_model(**PIRC), game, 1) == ["With White in the Pirc Defense, you won 32 and lost 0 of 32 games."]
    assert history_of_move(make_model(), game, 1) == [], "the player has no games in this opening"


def test_a_good_move_needs_no_history():
    game = analyzed("rapid_594")
    good = next(
        ply for ply, reviewed in enumerate(game.review.moves, start=1) if ply % 2 and reviewed.classification.value == "best"
    )

    assert history_of_move(make_model(), game, good) == []
