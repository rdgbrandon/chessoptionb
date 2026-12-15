"""Splits a game into opening, middlegame and endgame."""

from typing import Literal

import chess

Phase = Literal["opening", "middlegame", "endgame"]

OPENING_PLIES = 20
# Queens, rooks, bishops and knights of both sides together.
ENDGAME_PIECES = 6


def phase_of(board: chess.Board, ply: int) -> Phase:
    pieces = chess.popcount(board.occupied & ~board.pawns & ~board.kings)
    if pieces <= ENDGAME_PIECES:
        return "endgame"
    return "opening" if ply <= OPENING_PLIES else "middlegame"
