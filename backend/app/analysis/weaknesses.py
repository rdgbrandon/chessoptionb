"""Names what went wrong in an error, so that errors can be counted across games.

Every check asks the engine's lines for confirmation and stays silent when in
doubt: a wrong count here would turn into wrong advice.
"""

import re
from collections.abc import Iterator
from enum import StrEnum

import chess

from app.analysis.lines import material_change, settled_line
from app.analysis.material import PIECE_WORTH_NAMING, captured_value, exchange_gain, value_at
from app.analysis.motifs import find_motifs
from app.engine.stockfish import Line


# A tactic that wins less than this, in pawns, was not the reason for the error.
WORTH_WINNING = 2
FORKED = re.compile(r"_forks_(.*)")
PINNED = re.compile(r"_on_([a-h][1-8])_pinned_")
SQUARE = re.compile(r"_on_([a-h][1-8])")


class Weakness(StrEnum):
    HANGING_PIECE = "hanging_piece"
    IGNORED_THREAT = "ignored_threat"
    MISSED_FREE_PIECE = "missed_free_piece"
    ALLOWED_FORK = "allowed_fork"
    MISSED_FORK = "missed_fork"
    ALLOWED_PIN = "allowed_pin"
    BACK_RANK = "back_rank"
    ALLOWED_MATE = "allowed_mate"
    MISSED_MATE = "missed_mate"
    # For errors with none of the causes above.
    LOST_MATERIAL = "lost_material"
    MISSED_MATERIAL = "missed_material"


def find_weaknesses(before: chess.Board, after: chess.Board, best: Line, reply: Line) -> list[Weakness]:
    """Why the move between the two positions was an error. `best` was the engine's line, `reply` is its answer."""
    found = {
        *_loose_pieces(before, after, best, reply),
        *_missed_win(before, after, best),
        *_allowed_tactics(after, reply),
        *_checkmates(best, reply),
    }
    return [weakness for weakness in Weakness if weakness in found] or list(_short_tactic(before, after, best, reply))


def _loose_pieces(before: chess.Board, after: chess.Board, best: Line, reply: Line) -> Iterator[Weakness]:
    """Own pieces that can be taken now, could have been saved, and are lost in the engine's line."""
    move, side = after.peek(), before.turn
    if _change_after_move(before, after, reply) >= 0:
        return
    after_best = _play(before, best)
    for square in chess.SquareSet(after.occupied_co[side]):
        if value_at(after, square) < PIECE_WORTH_NAMING or not (gain := exchange_gain(after, square)):
            continue
        if square == move.to_square:
            if captured_value(before, move) < gain:  # Otherwise the move only starts a trade.
                yield Weakness.HANGING_PIECE
        elif after_best.color_at(square) == side and exchange_gain(after_best, square):
            continue  # The best move would not have saved it either.
        elif exchange_gain(before, square):
            yield Weakness.IGNORED_THREAT
        else:
            yield Weakness.HANGING_PIECE


def _missed_win(before: chess.Board, after: chess.Board, best: Line) -> Iterator[Weakness]:
    better = chess.Move.from_uci(best.pv[0])
    target = better.to_square
    if (
        captured_value(before, better) >= PIECE_WORTH_NAMING
        and exchange_gain(before, target)
        and after.peek().to_square != target
        and material_change(before, best) > 0
    ):
        yield Weakness.MISSED_FREE_PIECE
    if "fork" in _winning_tactics(before, best):
        yield Weakness.MISSED_FORK


def _allowed_tactics(after: chess.Board, reply: Line) -> Iterator[Weakness]:
    if not reply.pv:
        return
    tactics = _winning_tactics(after, reply)
    if "fork" in tactics:
        yield Weakness.ALLOWED_FORK
    if "pin" in tactics:
        yield Weakness.ALLOWED_PIN
    side = not after.turn
    answer = chess.Move.from_uci(reply.pv[0])
    first_rank = 0 if side == chess.WHITE else 7
    if (
        chess.square_rank(answer.to_square) == first_rank
        and after.gives_check(answer)
        and any(motif.startswith(chess.COLOR_NAMES[side]) and "_back_rank_" in motif for motif in find_motifs(after))
    ):
        yield Weakness.BACK_RANK


def _checkmates(best: Line, reply: Line) -> Iterator[Weakness]:
    """Mate scores are from the side to move: `best` is the player's view, `reply` the opponent's."""
    mates = best.mate is not None and best.mate > 0
    is_mated_anyway = best.mate is not None and best.mate <= 0
    if reply.mate is not None and reply.mate > 0 and not is_mated_anyway:
        yield Weakness.ALLOWED_MATE
    if mates and (reply.mate is None or reply.mate > 0):
        yield Weakness.MISSED_MATE


def _short_tactic(before: chess.Board, after: chess.Board, best: Line, reply: Line) -> Iterator[Weakness]:
    lost, won = _change_after_move(before, after, reply), material_change(before, best)
    if won - lost < WORTH_WINNING:
        return
    if lost <= -WORTH_WINNING:
        yield Weakness.LOST_MATERIAL
    elif won >= WORTH_WINNING:
        yield Weakness.MISSED_MATERIAL


def _change_after_move(before: chess.Board, after: chess.Board, reply: Line) -> int:
    """Material that the player wins or loses with the played move and the engine's best play after it."""
    return material_change(before, Line(cp=reply.cp, mate=reply.mate, pv=[after.peek().uci(), *reply.pv]))


def _winning_tactics(board: chess.Board, line: Line) -> set[str]:
    """Whether the first move of a line forks or pins pieces, and the line goes on to win one of them."""
    if material_change(board, line) < WORTH_WINNING:
        return set()
    captured = set()
    walk = board.copy(stack=False)
    for move in settled_line(board, line):
        if walk.turn == board.turn and walk.move_stack and walk.is_capture(move):
            captured.add(chess.square_name(move.to_square))
        walk.push(move)

    own, enemy = chess.COLOR_NAMES[board.turn], chess.COLOR_NAMES[not board.turn]
    found = set()
    for motif in set(find_motifs(_play(board, line))) - set(find_motifs(board)):
        if motif.startswith(own) and (fork := FORKED.search(motif)) and captured & set(SQUARE.findall(f"_{fork[1]}")):
            found.add("fork")
        if motif.startswith(enemy) and (pin := PINNED.search(motif)) and pin[1] in captured:
            found.add("pin")
    return found


def _play(board: chess.Board, line: Line) -> chess.Board:
    after = board.copy(stack=False)
    after.push(chess.Move.from_uci(line.pv[0]))
    return after
