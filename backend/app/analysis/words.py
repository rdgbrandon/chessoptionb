"""Says in plain words what a move does, so that the coach never has to read a position itself."""

from collections.abc import Iterator

import chess

from app.analysis.material import PIECE_VALUES, PIECE_WORTH_NAMING, exchange_gain, value_at

OPENING_MOVES = 12


def describe_move(board: chess.Board, move: chess.Move) -> str:
    """For example "White's knight on f3 takes Black's pawn on e5, giving check"."""
    side = _side(board.turn)
    target = chess.square_name(move.to_square)
    if board.is_castling(move):
        wing = "kingside" if board.is_kingside_castling(move) else "queenside"
        text = f"{side}'s king castles {wing}"
    else:
        mover = _owned(board, move.from_square)
        if board.is_en_passant(move):
            text = f"{mover} takes {_side(not board.turn)}'s pawn en passant, landing on {target}"
        elif board.is_capture(move):
            text = f"{mover} takes {_owned(board, move.to_square)}"
        else:
            text = f"{mover} moves to {target}"
        if move.promotion:
            text += f" and becomes a {chess.piece_name(move.promotion)}"

    after = board.copy(stack=False)
    after.push(move)
    if after.is_checkmate():
        return f"{text}, checkmate"
    return f"{text}, giving check" if after.is_check() else text


def purposes(board: chess.Board, move: chess.Move) -> list[str]:
    """What the move achieves on the board at first sight. These are facts; the player's intent stays a guess."""
    return list(_purposes(board, move))


def why_illegal(board: chess.Board, san: str) -> str:
    """The reason why the side to move cannot play `san`. Left to find one alone, a language model makes it up."""
    if san.rstrip("+#").replace("0", "O") in ("O-O", "O-O-O"):
        return _why_no_castling(board, kingside=san.count("-") == 1)
    if not (parts := chess.SAN_REGEX.match(san)):
        return "this is not how a move is written"

    letter, file, rank, square, _ = parts.groups()
    side, target = board.turn, chess.parse_square(square)
    if board.color_at(target) == side:
        return f"{_owned(board, target)} is in the way"
    piece = chess.PIECE_SYMBOLS.index(letter.lower()) if letter else chess.PAWN
    if piece == chess.PAWN:
        file = file or square[0]  # "d5" is never a capture.
    moves = [
        move for move in board.pseudo_legal_moves
        if move.to_square == target and board.piece_type_at(move.from_square) == piece
        and (file or "") + (rank or "") in ("", *_names(move.from_square))
    ]
    if not moves:
        return f"{_side(side)}'s {chess.piece_name(piece)} cannot get to {square} in one move"
    if legal := [move for move in moves if board.is_legal(move)]:
        return "it does not say which piece the pawn becomes" if legal[0].promotion else "more than one piece could make it"
    if piece == chess.KING:
        return f"{_attacker(board, target)} attacks {square}"
    return f"{_side(side)}'s king would be in check"


def _names(square: chess.Square) -> tuple[str, str, str]:
    name = chess.square_name(square)
    return name, name[0], name[1]


def _why_no_castling(board: chess.Board, kingside: bool) -> str:
    side, rank = board.turn, 0 if board.turn == chess.WHITE else 7
    king, rook = chess.square(4, rank), chess.square(7 if kingside else 0, rank)
    if board.king(side) != king:
        return f"{_side(side)}'s king has already left {chess.square_name(king)}"
    if board.piece_at(rook) != chess.Piece(chess.ROOK, side):
        return f"{_side(side)}'s rook is no longer on {chess.square_name(rook)}"
    if not board.castling_rights & chess.BB_SQUARES[rook]:
        return f"{_side(side)}'s king or rook has already moved"
    if blockers := [_owned(board, square) for square in chess.SquareSet.between(king, rook) if board.piece_at(square)]:
        names = ", ".join(blockers[:-1]) + " and " * (len(blockers) > 1) + blockers[-1]
        return f"{names} {'is' if len(blockers) == 1 else 'are'} between the king and the rook"
    if board.is_check():
        return f"{_side(side)}'s king is in check"
    crossed, lands = (chess.square(file, rank) for file in ((5, 6) if kingside else (3, 2)))
    if board.is_attacked_by(not side, crossed):
        return f"{_side(side)}'s king would pass {chess.square_name(crossed)}, which {_attacker(board, crossed)} attacks"
    return f"{_attacker(board, lands)} attacks {chess.square_name(lands)}"


def _attacker(board: chess.Board, target: chess.Square) -> str:
    """One piece of the other side that attacks the square, seen as if the king had already left its place."""
    without_king = board.copy(stack=False)
    without_king.remove_piece_at(board.king(board.turn))
    return _owned(board, min(without_king.attackers(not board.turn, target), key=lambda square: value_at(board, square) or 100))


def _purposes(board: chess.Board, move: chess.Move) -> Iterator[str]:
    side = board.turn
    after = board.copy(stack=False)
    after.push(move)
    piece = f"{_side(side)}'s {_piece(board, move.from_square)}"

    if board.is_check():
        yield "gets out of check"
    if board.move_stack and board.is_capture(move) and board.peek().to_square == move.to_square:
        yield "captures the piece that moved last"
    elif not board.is_check() and _was_saved(board, after, move.from_square, move.to_square):
        yield f"moves {piece} away from an attack"

    for target in after.attacks(move.to_square) & chess.SquareSet(after.occupied_co[not side]):
        if target in board.attacks(move.from_square):
            continue
        name = _owned(after, target)
        if _is_worth_attacking(after, move.to_square, target):
            yield f"attacks {name}"
        elif value_at(after, target) == value_at(after, move.to_square):
            yield f"offers a trade with {name}"

    for square in chess.SquareSet(board.occupied_co[side]) - chess.SquareSet([move.from_square]):
        if after.color_at(square) == side and _was_saved(board, after, square, square):
            yield f"protects {_owned(after, square)}"

    if board.piece_type_at(move.from_square) != chess.KING and chess.BB_SQUARES[move.to_square] & chess.BB_CENTER:
        yield f"places {piece} in the center"
    home = chess.BB_RANK_1 if side == chess.WHITE else chess.BB_RANK_8
    if board.fullmove_number <= OPENING_MOVES and chess.BB_SQUARES[move.from_square] & home:
        if board.is_castling(move):
            yield f"brings {_side(side)}'s king to safety"
        elif board.piece_type_at(move.from_square) in (chess.KNIGHT, chess.BISHOP):
            yield f"develops {piece}"


def _side(color: chess.Color) -> str:
    return chess.COLOR_NAMES[color].capitalize()


def _owned(board: chess.Board, square: chess.Square) -> str:
    """For example "White's knight on f3". The owner is always named: without it, small models mix up the sides."""
    return f"{_side(board.color_at(square))}'s {_piece(board, square)} on {chess.square_name(square)}"


def _piece(board: chess.Board, square: chess.Square) -> str:
    return chess.piece_name(board.piece_type_at(square))


def _was_saved(before: chess.Board, after: chess.Board, old: chess.Square, new: chess.Square) -> bool:
    """Whether a piece that could be won before the move no longer can be."""
    return (
        value_at(before, old) > 0
        and exchange_gain(before, old) > 0
        and not exchange_gain(after, new)
    )


def _is_worth_attacking(board: chess.Board, attacker: chess.Square, target: chess.Square) -> bool:
    if board.piece_type_at(target) == chess.KING or value_at(board, target) < PIECE_WORTH_NAMING:
        return False
    is_undefended = not board.is_attacked_by(not board.color_at(attacker), target)
    return is_undefended or value_at(board, target) > PIECE_VALUES[board.piece_type_at(attacker)]
