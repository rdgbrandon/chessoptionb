"""Piece values, material balance and static exchange evaluation."""

import chess

PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}
# Minor pieces and up: losing one of these is more than losing pawns.
PIECE_WORTH_NAMING = 3


def value_at(board: chess.Board, square: chess.Square) -> int:
    piece = board.piece_type_at(square)
    return PIECE_VALUES[piece] if piece else 0


def balance(board: chess.Board, side: chess.Color) -> int:
    """Material of `side` minus material of the other side, in pawns."""
    return sum(
        value * (len(board.pieces(piece, side)) - len(board.pieces(piece, not side)))
        for piece, value in PIECE_VALUES.items()
    )


def captured_value(board: chess.Board, move: chess.Move) -> int:
    """Value of the piece that `move` takes, or 0."""
    if board.is_en_passant(move):
        return PIECE_VALUES[chess.PAWN]
    return value_at(board, move.to_square) if board.is_capture(move) else 0


def exchange_gain(board: chess.Board, square: chess.Square) -> int:
    """Material the opponent wins by starting captures on `square`, with best play by both sides.

    This is a static exchange evaluation: each side always takes with its least
    valuable piece and may stop when going on would lose material.
    """
    piece = board.piece_at(square)
    if not piece:
        return 0
    return _gain(board.copy(stack=False), square, not piece.color)


def _gain(board: chess.Board, square: chess.Square, side: chess.Color) -> int:
    attackers = [
        attacker
        for attacker in board.attackers(side, square)
        if not board.is_pinned(side, attacker) or square in board.pin(side, attacker)
    ]
    if not attackers:
        return 0
    # The king captures last: it has no exchange value, but it cannot be exchanged either.
    attacker = min(
        attackers,
        key=lambda origin: (board.piece_type_at(origin) == chess.KING, value_at(board, origin)),
    )
    victim = value_at(board, square)
    piece = board.remove_piece_at(attacker)
    board.set_piece_at(square, piece)
    if piece.piece_type == chess.KING and board.is_attacked_by(not side, square):
        return 0  # The king may not capture a protected piece.
    return max(0, victim - _gain(board, square, not side))
