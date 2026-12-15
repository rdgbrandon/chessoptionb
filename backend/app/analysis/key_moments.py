"""Picks the moves of a game that are worth talking about."""

from app.analysis.classify import GOOD_MARGIN, Classification
from app.analysis.review import GameReview, MoveReview

MIN_MOMENTS = 3
MAX_MOMENTS = 5
STRONG = (Classification.BRILLIANT, Classification.GREAT)


def key_moments(review: GameReview, white: bool) -> list[MoveReview]:
    """The player's costliest moves, in game order. A clean game is filled up with their best moves."""
    own = [move for move in review.moves if (move.ply % 2 == 1) == white]
    errors = sorted((move for move in own if move.ep_loss >= GOOD_MARGIN), key=lambda move: -move.ep_loss)
    moments = errors[:MAX_MOMENTS]
    if len(moments) < MIN_MOMENTS:
        strong = [move for move in own if move.classification in STRONG]
        strong.sort(key=lambda move: STRONG.index(move.classification))
        moments += strong[: MIN_MOMENTS - len(moments)]
    return sorted(moments, key=lambda move: move.ply)
