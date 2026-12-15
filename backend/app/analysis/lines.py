"""Cuts engine lines to the part that is worth showing."""

import chess

from app.analysis.material import balance
from app.engine.stockfish import Line

# A line that ends in the middle of a trade is shown a little further, so that its material count is meaningful.
LINE_PLIES = 5
MAX_LINE_PLIES = 9


def settled_line(board: chess.Board, line: Line) -> list[chess.Move]:
    """The start of a line, cut where no trade is half finished."""
    moves = [chess.Move.from_uci(uci) for uci in line.pv]
    walk = board.copy(stack=False)
    for count, move in enumerate(moves, start=1):
        was_capture = walk.is_capture(move)
        walk.push(move)
        if count >= MAX_LINE_PLIES or (count >= LINE_PLIES and not was_capture):
            return moves[:count]
    return moves


def material_change(board: chess.Board, line: Line) -> int:
    """Material that the side to move wins or loses along the line, in pawns."""
    walk = board.copy(stack=False)
    for move in settled_line(board, line):
        walk.push(move)
    return balance(walk, board.turn) - balance(board, board.turn)
