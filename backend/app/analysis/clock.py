"""Thinking times from the clock comments in a Chess.com PGN."""

import io
import re
from dataclasses import dataclass

import chess.pgn

LOW_TIME_SHARE = 0.10


@dataclass(frozen=True)
class MoveTime:
    remaining_s: float | None = None
    spent_s: float | None = None
    # Under 10% of the starting time left when the move was made.
    in_time_trouble: bool = False


def move_times(pgn: str, time_control: str) -> list[MoveTime]:
    """One entry per move. Empty entries when the game has no clock, as in daily chess."""
    game = chess.pgn.read_game(io.StringIO(pgn))
    clocks = [node.clock() for node in game.mainline()]
    live = re.fullmatch(r"(\d+)(?:\+(\d+))?", time_control)
    if not live:
        return [MoveTime() for _ in clocks]

    base, increment = int(live[1]), int(live[2] or 0)
    times = []
    for index, remaining in enumerate(clocks):
        previous = clocks[index - 2] if index >= 2 else base
        if remaining is None or previous is None:
            times.append(MoveTime(remaining))
            continue
        spent = max(0.0, round(previous + increment - remaining, 1))
        times.append(MoveTime(remaining, spent, previous < base * LOW_TIME_SHARE))
    return times
