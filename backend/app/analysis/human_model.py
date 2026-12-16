"""What players of a given level would play, and which pieces that prediction rests on.

Nothing here needs PyTorch. The network itself is in maia.py, which is loaded only if MAIA_ENABLED is set.
"""

import logging
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import chess

from app.config import Settings
from app.db import Game

logger = logging.getLogger("uvicorn.error")

# Below this probability a move is unusual for the level, and the squares behind it explain nothing.
UNUSUAL = 0.05
TOP_SQUARES = 3
# A square counts as a top square only if it has at least this share of the strongest square's weight.
TOP_SHARE = 0.4

# Maia-3 learned from Lichess blitz games, so it needs Lichess blitz ratings. These are equal ratings from
# https://chessgoals.com/rating-comparison/ (July 2026). It has no daily ratings; they are read as rapid ones.
LICHESS_BLITZ = (1090, 1425, 1755, 2080, 2745)
CHESSCOM = {
    "bullet": (550, 920, 1385, 1900, 2915),
    "blitz": (500, 1000, 1500, 2000, 3000),
    "rapid": (815, 1255, 1655, 1995, 2430),
}
LOWEST, HIGHEST = 400, 3000


@dataclass(frozen=True)
class Prediction:
    """What the human model expects in one position, and why it expects the played move as much as it does."""

    rating_used: int
    played_prob: float
    top_move: chess.Move
    top_prob: float
    # How much the piece on each square speaks for the played move (or against it, if negative).
    weights: dict[chess.Square, float]

    @property
    def is_unusual(self) -> bool:
        return self.played_prob < UNUSUAL

    @property
    def heat(self) -> dict[chess.Square, float]:
        """The squares that speak for the move, strongest first, from 1 down to 0. Empty for an unusual move."""
        strongest = max(self.weights.values(), default=0)
        if self.is_unusual or strongest <= 0:
            return {}
        positive = {square: weight / strongest for square, weight in self.weights.items() if weight > 0}
        return dict(sorted(positive.items(), key=lambda item: -item[1]))

    @property
    def top_squares(self) -> list[chess.Square]:
        return [square for square, share in self.heat.items() if share >= TOP_SHARE][:TOP_SQUARES]


class HumanModel(Protocol):
    def predict(self, board: chess.Board, move: chess.Move, rating: int, opponent_rating: int) -> Prediction:
        """Both ratings are Lichess blitz ratings."""


def lichess_rating(rating: int, time_class: str) -> int:
    """The Lichess blitz rating of a player with this Chess.com rating."""
    known = CHESSCOM.get(time_class, CHESSCOM["rapid"])
    # Ratings outside the table continue its first or last section.
    start = min(max(bisect_right(known, rating) - 1, 0), len(known) - 2)
    low, high = known[start : start + 2]
    equal_low, equal_high = LICHESS_BLITZ[start : start + 2]
    equal = equal_low + (rating - low) * (equal_high - equal_low) / (high - low)
    return round(min(max(equal, LOWEST), HIGHEST))


def predict_move(model: HumanModel, game: Game, positions: Sequence[chess.Board], ply: int) -> Prediction | None:
    """The prediction for a move of a game, or None if the player had no choice."""
    before = positions[ply - 1]
    if before.legal_moves.count() == 1:
        return None
    white, black = (lichess_rating(rating, game.time_class) for rating in (game.white_rating, game.black_rating))
    rating, opponent_rating = (white, black) if before.turn == chess.WHITE else (black, white)
    return model.predict(before, positions[ply].peek(), rating, opponent_rating)


def load_human_model(settings: Settings) -> HumanModel | None:
    """The model chosen in the settings. The app works without it, so a missing installation is only logged."""
    if not settings.maia_enabled:
        return None
    try:
        from app.analysis.maia import Maia

        return Maia.load(settings.maia_model)
    except Exception as error:
        logger.error(
            "MAIA_ENABLED is set, but Maia could not be loaded: %s. `make dev` installs it; Docker needs --build.", error
        )
        return None
