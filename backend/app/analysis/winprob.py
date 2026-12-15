"""Centipawns to win probability, and win probability to move accuracy."""

import math

from app.config import WIN_PCT_SLOPE
from app.engine.stockfish import Line


def win_pct(line: Line) -> float:
    """Chance to win, 0 to 100, for the side to move in the line's position."""
    if line.mate is not None:
        return 100.0 if line.mate > 0 else 0.0
    return 50 + 50 * (2 / (1 + math.exp(-WIN_PCT_SLOPE * line.cp)) - 1)


def move_accuracy(win_pct_lost: float) -> float:
    """Lichess's accuracy of one move, 0 to 100, from the win probability it gave away."""
    return min(max(103.1668 * math.exp(-0.04354 * win_pct_lost) - 3.1669, 0.0), 100.0)
