"""Detects moves that give up material on purpose."""

from collections.abc import Sequence

import chess

from app.analysis.material import PIECE_WORTH_NAMING, balance, captured_value, exchange_gain, value_at
from app.engine.stockfish import Line

MIN_SACRIFICE = 2
LOOKAHEAD_PLIES = 6
# The opponent must take the piece at once. If it falls later in the line, a
# later move gave it up.
OFFER_PLIES = 1


def is_sacrifice(board: chess.Board, move: chess.Move, reply: Line, options: Sequence[Line] = ()) -> bool:
    """Whether `move` deliberately gives up a piece, or the exchange, for at least 2 pawns net.

    `reply` is the engine's best line after the move, starting with the opponent.
    `options` are the engine's lines before the move. When the player also loses
    the material in each of those, the loss was forced and is not a sacrifice.
    """
    if _stops_a_promotion(board, move):
        return False
    replies = [chess.Move.from_uci(uci) for uci in reply.pv]
    mover_mates = reply.mate is not None and reply.mate <= 0
    return _gives_up_material(board, move, replies, mover_mates, OFFER_PLIES) and _had_a_choice(board, move, options)


def offers_piece(board: chess.Board, move: chess.Move, options: Sequence[Line] = ()) -> bool:
    """Whether `move` deliberately leaves a piece to be taken, even if the best reply declines it."""
    # Answering a check is not an offer.
    if board.is_check() or _stops_a_promotion(board, move):
        return False
    return _can_lose_a_piece(board, move) and _had_a_choice(board, move, options)


def _stops_a_promotion(board: chess.Board, move: chess.Move) -> bool:
    """Whether the move takes a pawn that is one step from promoting: routine defence, even at the cost of a piece."""
    pawns = board.pieces(chess.PAWN, not board.turn)
    last_step = chess.BB_RANK_2 if board.turn == chess.WHITE else chess.BB_RANK_7
    return move.to_square in pawns & last_step


def _can_lose_a_piece(board: chess.Board, move: chess.Move) -> bool:
    """Whether the opponent can answer `move` by winning a piece, by counting captures alone."""
    after = board.copy(stack=False)
    after.push(move)
    start = balance(board, board.turn)
    return any(
        _wins_material(after, reply, start)
        for reply in after.legal_moves
        if value_at(after, reply.to_square) >= PIECE_WORTH_NAMING
    )


def _wins_material(after: chess.Board, capture: chess.Move, start: int) -> bool:
    """Whether the mover is still at least 2 pawns down after the best capture in return."""
    mover = not after.turn
    taken = after.copy(stack=False)
    taken.push(capture)
    won_back = max((exchange_gain(taken, reply.to_square) for reply in taken.legal_moves), default=0)
    return balance(taken, mover) - start + won_back <= -MIN_SACRIFICE


def _had_a_choice(board: chess.Board, move: chess.Move, options: Sequence[Line]) -> bool:
    alternatives = [option for option in options if option.pv[0] != move.uci()]
    return not alternatives or any(_keeps_material(board, option) for option in alternatives)


def _keeps_material(board: chess.Board, option: Line) -> bool:
    if option.mate is not None and option.mate < 0:
        return False  # Being mated is no way to keep a piece.
    move, *replies = [chess.Move.from_uci(uci) for uci in option.pv]
    if not replies:  # A search cut short can report the move alone.
        return not _can_lose_a_piece(board, move)
    # Unlike the played move, an alternative that loses the piece a little later still loses it.
    return not _gives_up_material(board, move, replies, option.mate is not None, LOOKAHEAD_PLIES)


def _gives_up_material(
    board: chess.Board, move: chess.Move, replies: Sequence[chess.Move], mover_mates: bool, offer_plies: int
) -> bool:
    after = board.copy(stack=False)
    after.push(move)
    start = balance(board, board.turn)
    return _loses_piece_along(after, replies, start, mover_mates, offer_plies) or _leaves_piece_hanging(
        after, replies, start
    )


def _loses_piece_along(
    after: chess.Board, replies: Sequence[chess.Move], start: int, mover_mates: bool, offer_plies: int
) -> bool:
    mover = not after.turn
    line = after.copy(stack=False)
    # Compare only after the mover's replies. Halfway through a trade the
    # opponent has captured and the mover has not yet recaptured.
    changes = []
    lost_a_piece = promoted = False
    for ply, reply in enumerate(replies, start=1):
        if line.turn == mover:
            promoted = promoted or reply.promotion is not None
        elif ply <= offer_plies:
            lost_a_piece = lost_a_piece or captured_value(line, reply) >= PIECE_WORTH_NAMING
        line.push(reply)
        if line.turn != mover:
            changes.append(balance(line, mover) - start)
    near = changes[: LOOKAHEAD_PLIES // 2]
    if not lost_a_piece or not near or min(near) > -MIN_SACRIFICE:
        return False
    # Read to the end of the line: a piece can also be won back just past the first 6 plies.
    return max(near[-1], changes[-1]) <= -MIN_SACRIFICE or mover_mates or promoted


def _leaves_piece_hanging(after: chess.Board, replies: Sequence[chess.Move], start: int) -> bool:
    """The engine's best reply takes an under-protected piece, and the mover does not simply take back."""
    if not replies or value_at(after, replies[0].to_square) < PIECE_WORTH_NAMING:
        return False
    mover = not after.turn
    # Count what the move itself captured, so that the first half of a trade is not a sacrifice.
    already_won = balance(after, mover) - start
    if already_won - exchange_gain(after, replies[0].to_square) > -MIN_SACRIFICE:
        return False
    line = after.copy(stack=False)
    for reply in replies[:2]:
        line.push(reply)
    return balance(line, mover) - start <= -MIN_SACRIFICE
