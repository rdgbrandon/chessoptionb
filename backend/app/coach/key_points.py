"""Writes the main points about a move as finished sentences.

Small models misread raw lines: they mix up who takes what. These sentences are
true by construction, so the model only has to connect them and put them in its
own words.
"""

from collections.abc import Iterator

import chess

from app.analysis.classify import GOOD_MARGIN, STRONG, Classification
from app.analysis.motifs import find_motifs
from app.analysis.material import PIECE_WORTH_NAMING, captured_value, exchange_gain, value_at
from app.analysis.words import describe_move, purposes
from app.analysis.winprob import win_pct
from app.coach.student_view import motif_in_words
from app.engine.stockfish import Line

# Differences in winning chances below this, in percentage points, are not worth a sentence.
CLEAR_DIFFERENCE = 2


def key_points(
    before: chess.Board,
    after: chess.Board,
    lines: list[Line],
    reply: Line,
    classification: Classification,
    ep_loss: float,
    change: int,
    best_change: int,
) -> list[str]:
    """`change` is the material the mover wins or loses after the move, and `best_change` after the best move."""
    move = after.peek()
    if classification == Classification.BOOK:
        return [f"{before.san(move)} is a known opening move.", *_plain(before, move)]
    if ep_loss >= GOOD_MARGIN:
        missed = _missed_chance(before) if classification == Classification.MISS else []
        return [
            *missed,
            *_what_goes_wrong(before, after, reply, change),
            *_what_was_better(before, move, lines, best_change),
        ]
    if classification in STRONG:
        return [*_plain(before, move), *_why_it_works(before, after, lines, reply, change)]
    return [*_plain(before, move), *_compared_with_best(before, after, lines, reply)]


def _plain(board: chess.Board, move: chess.Move) -> Iterator[str]:
    yield f"{board.san(move)}: {describe_move(board, move)}."
    if found := purposes(board, move):
        yield f"The move {_join(found)}."


def _missed_chance(board: chess.Board) -> list[str]:
    earlier = board.copy()
    move = earlier.pop()
    return [f"{_side(earlier.turn)}'s last move, {earlier.san(move)}, was an error, and this was the chance to punish it."]


def _what_goes_wrong(before: chess.Board, after: chess.Board, reply: Line, change: int) -> Iterator[str]:
    move = after.peek()
    san, side = before.san(move), _side(before.turn)
    for square in _loose_pieces(after, before.turn):
        piece = f"{side}'s {_piece(after, square)} on {chess.square_name(square)}"
        taker = _taker(after, square)
        if square == move.to_square:
            if captured_value(before, move) >= exchange_gain(after, square):
                yield f"After {san}, {taker} can take back on {chess.square_name(square)}, so the move only starts a trade."
            else:
                yield f"After {san}, {piece} can be taken by {taker}."
        elif exchange_gain(before, square) > 0:
            yield f"{piece} was already in danger, because {taker} can take it, and {san} does not fix that."
        else:
            yield f"{san} leaves {piece} in danger: {taker} can take it."

    if reply.mate is not None and reply.mate > 0:
        yield f"{san} allows {_side(after.turn)}'s forced checkmate in {reply.mate}."
    yield from _best_reply(after, reply)
    if change < 0:
        yield f"With best play from both sides, {san} loses material worth {_pawns(change)}."
    elif change > 0:
        yield f"With best play from both sides, {san} wins material worth {_pawns(change)}, but there was something better."
    yield f"{side}'s winning chances are {100 - win_pct(reply):.0f}% after {san}."


def _best_reply(after: chess.Board, reply: Line) -> Iterator[str]:
    if not reply.pv:
        return
    answer = chess.Move.from_uci(reply.pv[0])
    text = f"{_side(after.turn)}'s best reply is {after.san(answer)}: {describe_move(after, answer)}"
    found = [purpose for purpose in purposes(after, answer) if purpose.startswith("attacks")]
    yield f"{text}. It {_join(found)}." if found else f"{text}."
    then = after.copy(stack=False)
    then.push(answer)
    yield from _new_tactics(after, then, after.turn)


def _new_tactics(before: chess.Board, after: chess.Board, side: chess.Color) -> Iterator[str]:
    """Forks, pins and back-rank trouble that a move of `side` creates for the other side."""
    known = set(find_motifs(before))
    for motif in find_motifs(after):
        if motif in known:
            continue
        own, enemy = chess.COLOR_NAMES[side], chess.COLOR_NAMES[not side]
        if motif.startswith(own) and "_forks_" in motif:
            yield f"This is a fork: {motif_in_words(motif).replace(' forks ', ' attacks ')}."
        elif motif.startswith(enemy) and ("_pinned_" in motif or "_back_rank_" in motif):
            yield f"{motif_in_words(motif)}."


def _what_was_better(before: chess.Board, move: chess.Move, lines: list[Line], change: int) -> Iterator[str]:
    best = lines[0]
    better = chess.Move.from_uci(best.pv[0])
    if better == move:
        return
    san, side = before.san(better), _side(before.turn)
    yield f"{san} was better: {describe_move(before, better)}. After it, {side}'s winning chances are {win_pct(best):.0f}%."
    if best.mate is not None and best.mate > 0:
        yield f"{san} forces checkmate in {best.mate}."
    elif change > 0:
        yield f"With best play from both sides, {san} wins material worth {_pawns(change)}."
    if found := purposes(before, better):
        yield f"{san} {_join(found)}."
    after = before.copy(stack=False)
    after.push(better)
    for square in _loose_pieces(before, before.turn):
        if after.color_at(square) == before.turn and not exchange_gain(after, square) and square != better.from_square:
            yield f"After {san}, {side}'s {_piece(before, square)} on {chess.square_name(square)} is no longer in danger."


def _why_it_works(
    before: chess.Board, after: chess.Board, lines: list[Line], reply: Line, change: int
) -> Iterator[str]:
    move = after.peek()
    san, side = before.san(move), _side(before.turn)
    if after.is_checkmate():
        return
    for square in _loose_pieces(after, before.turn):
        yield (
            f"{side}'s {_piece(after, square)} on {chess.square_name(square)} is left to be taken: "
            f"{_taker(after, square)} can take it. That is the sacrifice."
        )
    yield from _new_tactics(before, after, before.turn)
    if reply.mate is not None and reply.mate <= 0:
        moves = "on the next move" if reply.mate == -1 else f"in {-reply.mate} more moves"
        yield f"Whatever the answer is, {side}'s checkmate follows {moves}."
    elif change:
        verb = "wins" if change > 0 else "gives up"
        yield f"With best play from both sides, {san} {verb} material worth {_pawns(change)}."
    if reply.pv:
        yield from _best_reply(after, reply)
        if len(reply.pv) > 1:
            walk = after.copy(stack=False)
            walk.push(chess.Move.from_uci(reply.pv[0]))
            answer = chess.Move.from_uci(reply.pv[1])
            yield f"Then comes {walk.san(answer)}: {describe_move(walk, answer)}."
    yield f"{side}'s winning chances are {100 - win_pct(reply):.0f}% after {san}."
    others = [line for line in lines if line.pv[0] != move.uci()]
    if others:
        second = before.san(chess.Move.from_uci(others[0].pv[0]))
        yield (
            f"{side}'s second-best move was {second}. "
            f"After it, {side}'s winning chances would be {win_pct(others[0]):.0f}%."
        )


def _compared_with_best(before: chess.Board, after: chess.Board, lines: list[Line], reply: Line) -> Iterator[str]:
    move, best = after.peek(), chess.Move.from_uci(lines[0].pv[0])
    san, side = before.san(move), _side(before.turn)
    chance, best_chance = 100 - win_pct(reply), win_pct(lines[0])
    if before.legal_moves.count() == 1:
        yield f"{san} was the only legal move."
    elif move == best:
        yield f"{san} is the engine's first choice."
    elif best_chance - chance < CLEAR_DIFFERENCE:
        yield f"The engine likes {before.san(best)} about equally."
    else:
        yield (
            f"The engine slightly prefers {before.san(best)}: {describe_move(before, best)}. "
            f"{side}'s winning chances would be {best_chance:.0f}% instead of {chance:.0f}%."
        )
        return
    if not after.is_game_over():
        yield f"{side}'s winning chances are {chance:.0f}% after {san}."


def threats(board: chess.Board) -> list[str]:
    """Which pieces could be won by taking them, for each side."""
    found = []
    for side in chess.COLORS:
        loose = _loose_pieces(board, side)
        for square in loose:
            piece = f"{_side(side)}'s {_piece(board, square)} on {chess.square_name(square)}"
            found.append(f"{piece} is in danger: {_taker(board, square)} can take it.")
        if not loose:
            found.append(f"None of {_side(side)}'s pieces can be won by simply taking it.")
    return found


def offered_captures(after: chess.Board, reply: Line) -> list[chess.Move]:
    """Captures that accept a sacrifice which the engine would rather decline."""
    captures = []
    for square in _loose_pieces(after, not after.turn):
        if value_at(after, square) < PIECE_WORTH_NAMING or (reply.pv and chess.parse_square(reply.pv[0][2:4]) == square):
            continue
        takers = [move for move in after.legal_moves if move.to_square == square]
        captures += sorted(takers, key=lambda move: value_at(after, move.from_square) or 100)[:1]
    return captures


def _loose_pieces(board: chess.Board, side: chess.Color) -> list[chess.Square]:
    """Pieces of `side` that can be won, most valuable first. Pawns only when nothing bigger is loose."""
    loose = [square for square in chess.SquareSet(board.occupied_co[side]) if exchange_gain(board, square) > 0]
    loose.sort(key=lambda square: -value_at(board, square))
    pieces = [square for square in loose if value_at(board, square) >= PIECE_WORTH_NAMING]
    return (pieces or loose)[:2]


def _taker(board: chess.Board, square: chess.Square) -> str:
    side = not board.color_at(square)
    attackers = [
        origin for origin in board.attackers(side, square)
        if not board.is_pinned(side, origin) or square in board.pin(side, origin)
    ]
    attacker = min(attackers, key=lambda origin: value_at(board, origin) or 100)  # the king last
    return f"{_side(side)}'s {_piece(board, attacker)} on {chess.square_name(attacker)}"


def _piece(board: chess.Board, square: chess.Square) -> str:
    return chess.piece_name(board.piece_type_at(square))


def _side(color: chess.Color) -> str:
    return chess.COLOR_NAMES[color].capitalize()


def _pawns(change: int) -> str:
    return "1 pawn" if abs(change) == 1 else f"{abs(change)} pawns"


def _join(phrases: list[str]) -> str:
    return phrases[0] if len(phrases) == 1 else f"{', '.join(phrases[:-1])} and {phrases[-1]}"
