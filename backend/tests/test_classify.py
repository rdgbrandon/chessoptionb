import pytest

from app.analysis.classify import Classification as C
from app.analysis.classify import MoveFacts, classify


def facts(**changes) -> MoveFacts:
    return MoveFacts(**{"ep_before": 0.5, "ep_loss": 0.0, "is_best": False} | changes)


@pytest.mark.parametrize(
    ("ep_loss", "expected"),
    [
        (0.0, C.EXCELLENT),
        (0.02, C.EXCELLENT),
        (0.021, C.GOOD),
        (0.05, C.INACCURACY),
        (0.10, C.MISTAKE),
        (0.199, C.MISTAKE),
        (0.20, C.BLUNDER),
        (1.0, C.BLUNDER),
    ],
)
def test_base_table(ep_loss, expected):
    assert classify(facts(ep_loss=ep_loss)) == expected


def test_engine_choice_is_best():
    assert classify(facts(is_best=True, gap_to_second=0.05)) == C.BEST


def test_book_comes_first():
    assert classify(facts(is_book=True, is_forced=True, is_best=True)) == C.BOOK


def test_a_blunder_is_never_book():
    assert classify(facts(is_book=True, ep_loss=0.5)) == C.BLUNDER


def test_only_legal_move_is_forced():
    assert classify(facts(is_forced=True, is_best=True, is_sacrifice=True)) == C.FORCED


class TestBrilliant:
    def test_sound_sacrifice(self):
        assert classify(facts(is_sacrifice=True, ep_loss=0.02)) == C.BRILLIANT

    @pytest.mark.parametrize(
        "changes",
        [
            {"ep_loss": 0.03},
            {"ep_before": 0.29},  # already losing
            {"ep_before": 0.91},  # already winning
            {"is_recapture": True, "is_even_recapture": True},
        ],
    )
    def test_is_withheld(self, changes):
        assert classify(facts(is_sacrifice=True) if not changes else facts(is_sacrifice=True, **changes)) != C.BRILLIANT

    def test_declined_offer_counts_only_as_the_only_good_move(self):
        assert classify(facts(offers_piece=True, is_best=True, gap_to_second=0.15)) == C.BRILLIANT
        assert classify(facts(offers_piece=True, is_best=True, gap_to_second=0.10)) == C.BEST


class TestGreat:
    def test_only_good_move(self):
        assert classify(facts(is_best=True, gap_to_second=0.15)) == C.GREAT

    def test_needs_the_engines_choice(self):
        assert classify(facts(is_best=False, gap_to_second=0.4)) == C.EXCELLENT

    def test_obvious_recapture_is_just_best(self):
        assert classify(facts(is_best=True, gap_to_second=0.4, is_recapture=True)) == C.BEST


class TestMiss:
    def test_failing_to_punish_an_error(self):
        assert classify(facts(opponent_ep_loss=0.10, ep_before=0.8, ep_loss=0.25)) == C.MISS

    def test_small_slip_is_not_a_miss(self):
        assert classify(facts(opponent_ep_loss=0.3, ep_before=0.8, ep_loss=0.06)) == C.INACCURACY

    def test_nothing_to_miss_when_still_worse(self):
        assert classify(facts(opponent_ep_loss=0.19, ep_before=0.26, ep_loss=0.17)) == C.MISTAKE
