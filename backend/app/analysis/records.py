"""What one game shows about one of its players, move by move. The profile is counted from these records."""

from collections.abc import Sequence

import chess
from pydantic import BaseModel, TypeAdapter

from app.analysis.classify import ERRORS, Classification
from app.analysis.clock import move_times
from app.analysis.phase import Phase, phase_of
from app.analysis.review import credit_played_moves, review_game
from app.analysis.weaknesses import Weakness, find_weaknesses
from app.db import Game
from app.engine.stockfish import Line


class MoveRecord(BaseModel):
    """One move of the player."""

    ply: int
    # The piece that moved, such as "knight".
    piece: str
    classification: Classification
    phase: Phase
    ep_loss: float
    # Under 10% of the clock left. None in games without a clock.
    low_on_time: bool | None
    # What went wrong. Only errors have any.
    weaknesses: list[Weakness]


# Raise this whenever the rules judge a move differently, so that stored records are made again.
RULES_VERSION = 2
RECORDS = TypeAdapter(list[MoveRecord])


def record_moves(
    game: Game, positions: Sequence[chess.Board], lines: Sequence[list[Line]], white: bool
) -> list[MoveRecord]:
    lines = credit_played_moves(positions, lines)
    review = review_game(positions, lines)
    times = move_times(game.pgn, game.time_control)
    records = []
    for move in review.moves:
        before, after = positions[move.ply - 1], positions[move.ply]
        if before.turn != white:
            continue
        time = times[move.ply - 1]
        is_error = move.classification in ERRORS
        records.append(
            MoveRecord(
                ply=move.ply,
                piece=chess.piece_name(before.piece_type_at(after.peek().from_square)),
                classification=move.classification,
                phase=phase_of(before, move.ply),
                ep_loss=move.ep_loss,
                low_on_time=time.in_time_trouble if time.spent_s is not None else None,
                weaknesses=find_weaknesses(before, after, lines[move.ply - 1][0], lines[move.ply][0]) if is_error else [],
            )
        )
    return records
