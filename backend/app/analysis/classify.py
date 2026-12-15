"""Move classification rules. Deterministic: the LLM never decides a class."""

from dataclasses import dataclass
from enum import StrEnum

BEST_MARGIN = 0.02
GOOD_MARGIN = 0.05
MISTAKE_MARGIN = 0.10
BLUNDER_MARGIN = 0.20

ONLY_MOVE_GAP = 0.15
MISS_MIN_EP = 0.50
BRILLIANT_MIN_EP = 0.30
BRILLIANT_MAX_EP = 0.90


class Classification(StrEnum):
    BRILLIANT = "brilliant"
    GREAT = "great"
    BEST = "best"
    EXCELLENT = "excellent"
    GOOD = "good"
    BOOK = "book"
    FORCED = "forced"
    INACCURACY = "inaccuracy"
    MISTAKE = "mistake"
    MISS = "miss"
    BLUNDER = "blunder"

    @property
    def label(self) -> str:
        return self.value.capitalize()


STRONG = (Classification.BRILLIANT, Classification.GREAT)
# A Book move can cost a little too, but it is not an error.
ERRORS = (Classification.INACCURACY, Classification.MISTAKE, Classification.MISS, Classification.BLUNDER)


@dataclass(frozen=True)
class MoveFacts:
    """Everything the rules look at. Expected points (EP) run from 0 to 1, for the mover."""

    ep_before: float
    ep_loss: float
    is_best: bool
    # EP between the engine's first and second choice; None when there is no second line.
    gap_to_second: float | None = None
    is_book: bool = False
    is_forced: bool = False
    is_sacrifice: bool = False
    # Leaves a piece to be taken, whether or not the best reply takes it.
    offers_piece: bool = False
    # Takes back on the square where the opponent has just captured.
    is_recapture: bool = False
    # Such a recapture that also wins back at least what was lost.
    is_even_recapture: bool = False
    # EP the opponent gave away with the move before this one.
    opponent_ep_loss: float = 0.0


def classify(facts: MoveFacts) -> Classification:
    # A losing line can be named theory too (2. g4 in the Fool's Mate), so a blunder is never "Book".
    if facts.is_book and facts.ep_loss < BLUNDER_MARGIN:
        return Classification.BOOK
    if facts.is_forced:
        return Classification.FORCED
    is_only_good_move = (
        facts.is_best
        and facts.gap_to_second is not None
        and facts.gap_to_second >= ONLY_MOVE_GAP
        and not facts.is_recapture
    )
    if (
        # A sacrifice the opponent does best to decline counts only when nothing else was good.
        (facts.is_sacrifice or (facts.offers_piece and is_only_good_move))
        and facts.ep_loss <= BEST_MARGIN
        and BRILLIANT_MIN_EP <= facts.ep_before <= BRILLIANT_MAX_EP
        and not facts.is_even_recapture
    ):
        return Classification.BRILLIANT
    if is_only_good_move:
        return Classification.GREAT
    # The opponent's error must have left an advantage to miss. Going from bad to worse is a plain mistake.
    if (
        facts.opponent_ep_loss >= MISTAKE_MARGIN
        and facts.ep_loss >= MISTAKE_MARGIN
        and facts.ep_before >= MISS_MIN_EP
    ):
        return Classification.MISS
    return _by_ep_loss(facts)


def _by_ep_loss(facts: MoveFacts) -> Classification:
    if facts.is_best:
        return Classification.BEST
    if facts.ep_loss <= BEST_MARGIN:
        return Classification.EXCELLENT
    if facts.ep_loss < GOOD_MARGIN:
        return Classification.GOOD
    if facts.ep_loss < MISTAKE_MARGIN:
        return Classification.INACCURACY
    if facts.ep_loss < BLUNDER_MARGIN:
        return Classification.MISTAKE
    return Classification.BLUNDER
