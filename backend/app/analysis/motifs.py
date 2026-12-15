"""Names the tactical motifs in a position, each with its squares.

The coach may only mention motifs from this list, so every check prefers to
stay silent over reporting something doubtful.
"""

from collections.abc import Iterator

import chess

from app.analysis.material import PIECE_VALUES, PIECE_WORTH_NAMING, exchange_gain, value_at

MAX_MATE_THREAT = 3
HEAVY_PIECES = (chess.ROOK, chess.QUEEN)


def find_motifs(board: chess.Board, mate_in: int | None = None) -> list[str]:
    """Motifs for both sides, such as "white_knight_on_e5_hanging".

    `mate_in` is the engine's mate score for the side to move: positive when
    that side mates, negative when it gets mated.
    """
    motifs = [*_check(board), *_mate_threat(board, mate_in)]
    for side in chess.COLORS:
        motifs += _hanging_and_trapped(board, side)
        motifs += _pins(board, side)
        motifs += _forks(board, side)
        motifs += _back_rank(board, side)
    return motifs


def _name(board: chess.Board, square: chess.Square) -> str:
    piece = board.piece_at(square)
    return f"{chess.COLOR_NAMES[piece.color]}_{chess.piece_name(piece.piece_type)}_on_{chess.square_name(square)}"


def _pieces(board: chess.Board, side: chess.Color) -> chess.SquareSet:
    """Squares of all pieces of a side except its king."""
    return chess.SquareSet(board.occupied_co[side] & ~board.kings)


def _check(board: chess.Board) -> Iterator[str]:
    if board.is_check():
        outcome = "checkmated" if board.is_checkmate() else "in_check"
        givers = "_and_".join(_name(board, square) for square in board.checkers())
        yield f"{chess.COLOR_NAMES[board.turn]}_king_{outcome}_by_{givers}"


def _mate_threat(board: chess.Board, mate_in: int | None) -> Iterator[str]:
    if mate_in and abs(mate_in) <= MAX_MATE_THREAT:
        side = board.turn if mate_in > 0 else not board.turn
        yield f"{chess.COLOR_NAMES[side]}_mates_in_{abs(mate_in)}"


def _hanging_and_trapped(board: chess.Board, side: chess.Color) -> Iterator[str]:
    for square in _pieces(board, side):
        if exchange_gain(board, square) > 0:
            yield f"{_name(board, square)}_hanging"
            if value_at(board, square) >= PIECE_WORTH_NAMING and _is_trapped(board, square):
                yield f"{_name(board, square)}_trapped"


def _is_trapped(board: chess.Board, square: chess.Square) -> bool:
    """Whether an attacked piece has no square where it would be safe."""
    side = board.color_at(square)
    to_move = board.copy(stack=False)
    if to_move.turn != side:
        if to_move.is_check():
            return False  # The other side must answer the check first.
        to_move.push(chess.Move.null())
    if to_move.is_check():
        return False  # The king has to be dealt with, which says nothing about this piece.

    worth = value_at(board, square)
    for move in to_move.generate_legal_moves(from_mask=chess.BB_SQUARES[square]):
        won = value_at(to_move, move.to_square)
        after = to_move.copy(stack=False)
        after.push(move)
        if won >= worth or exchange_gain(after, move.to_square) <= won:
            return False
    return True


def _pins(board: chess.Board, side: chess.Color) -> Iterator[str]:
    for square in _pieces(board, side):
        if board.is_pinned(side, square):
            yield f"{_name(board, square)}_pinned_to_king"


def _forks(board: chess.Board, side: chess.Color) -> Iterator[str]:
    """One safe piece that attacks two or more pieces it could profitably take."""
    for square in chess.SquareSet(board.occupied_co[side]):
        if exchange_gain(board, square) > 0 or board.is_pinned(side, square):
            continue
        targets = [
            target
            for target in board.attacks(square) & chess.SquareSet(board.occupied_co[not side])
            if _is_fork_target(board, square, target)
        ]
        # Two loose pawns are not worth calling a fork.
        if len(targets) >= 2 and any(board.piece_type_at(target) != chess.PAWN for target in targets):
            yield f"{_name(board, square)}_forks_" + "_and_".join(_name(board, target) for target in targets)


def _is_fork_target(board: chess.Board, square: chess.Square, target: chess.Square) -> bool:
    if board.piece_type_at(target) == chess.KING:
        return board.piece_type_at(square) != chess.KING
    is_undefended = not board.is_attacked_by(not board.color_at(square), target)
    attacker = board.piece_type_at(square)
    return is_undefended or (attacker != chess.KING and value_at(board, target) > PIECE_VALUES[attacker])


def _back_rank(board: chess.Board, side: chess.Color) -> Iterator[str]:
    """A king shut in on its first rank that an enemy rook or queen can reach."""
    king = board.king(side)
    rank = chess.BB_RANK_1 if side == chess.WHITE else chess.BB_RANK_8
    if king is None or not chess.BB_SQUARES[king] & rank:
        return
    forward = board.attacks(king) & ~chess.SquareSet(rank)
    if any(board.color_at(square) != side and not board.is_attacked_by(not side, square) for square in forward):
        return
    for piece_type in HEAVY_PIECES:
        for attacker in board.pieces(piece_type, not side):
            entries = board.attacks(attacker) & chess.SquareSet(rank & ~board.occupied_co[side])
            # An entry square guarded by anything but the king is not a weakness.
            if any(not board.attackers(side, entry) - chess.SquareSet([king]) for entry in entries):
                yield (
                    f"{chess.COLOR_NAMES[side]}_king_on_{chess.square_name(king)}"
                    f"_back_rank_weak_to_{_name(board, attacker)}"
                )
                return
