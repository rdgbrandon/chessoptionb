"""Combines engine lines and rules into the review of one game."""

import io
from collections.abc import Sequence
from typing import Literal

import chess
import chess.pgn
from pydantic import BaseModel

from app.analysis.classify import BEST_MARGIN, Classification, MoveFacts, classify
from app.analysis.lines import settled_line
from app.analysis.material import captured_value
from app.analysis.openings import is_book
from app.analysis.sacrifice import is_sacrifice, offers_piece
from app.analysis.winprob import move_accuracy, win_pct
from app.engine.stockfish import Line


class Evaluation(BaseModel):
    """An evaluation from white's point of view."""

    cp: int | None
    mate: int | None
    win_pct: float


class BestMove(BaseModel):
    san: str
    uci: str
    # The engine's line in UCI notation, starting with this move.
    line: list[str]


class MoveReview(BaseModel):
    ply: int
    classification: Classification
    evaluation: Evaluation
    ep_loss: float
    best: BestMove
    # Moves in UCI notation that are practically as good as the best one.
    good_moves: list[str]
    # The engine's best play for both sides after the played move.
    continuation: list[str]


class GameReview(BaseModel):
    start: Evaluation
    moves: list[MoveReview]
    # None when a side made no move that counts.
    accuracy: dict[Literal["white", "black"], float | None]


def game_positions(pgn: str) -> list[chess.Board]:
    """The start position and the position after every move, each with its history."""
    game = chess.pgn.read_game(io.StringIO(pgn))
    board = game.board()
    positions = [board.copy()]
    for move in game.mainline_moves():
        board.push(move)
        positions.append(board.copy())
    return positions


def review_game(positions: Sequence[chess.Board], lines: Sequence[list[Line]]) -> GameReview:
    """Classify every move. `lines[i]` holds the engine lines for `positions[i]`."""
    lines = credit_played_moves(positions, lines)
    moves: list[MoveReview] = []
    accuracies: dict[chess.Color, list[float]] = {chess.WHITE: [], chess.BLACK: []}

    for ply in range(1, len(positions)):
        before, after = positions[ply - 1], positions[ply]
        facts = move_facts(before, after, lines[ply - 1], lines[ply], moves[-1].ep_loss if moves else 0.0, ply)
        classification = classify(facts)
        if classification != Classification.FORCED:
            accuracies[before.turn].append(move_accuracy(100 * facts.ep_loss))
        choices, reply = lines[ply - 1], lines[ply][0]
        best = chess.Move.from_uci(choices[0].pv[0])
        played = Line(cp=reply.cp, mate=reply.mate, pv=[after.peek().uci(), *reply.pv])
        moves.append(
            MoveReview(
                ply=ply,
                classification=classification,
                evaluation=evaluate(after, reply),
                ep_loss=facts.ep_loss,
                best=BestMove(
                    san=before.san(best), uci=best.uci(), line=[move.uci() for move in settled_line(before, choices[0])]
                ),
                good_moves=[
                    choice.pv[0] for choice in choices if win_pct(choices[0]) - win_pct(choice) <= 100 * BEST_MARGIN
                ],
                continuation=[move.uci() for move in settled_line(before, played)[1:]],
            )
        )

    return GameReview(
        start=evaluate(positions[0], lines[0][0]),
        moves=moves,
        accuracy={
            chess.COLOR_NAMES[side]: sum(values) / len(values) if values else None
            for side, values in accuracies.items()
        },
    )


def credit_played_moves(positions: Sequence[chess.Board], lines: Sequence[list[Line]]) -> list[list[Line]]:
    """Put a played move first where the engine saw only afterwards that it was the best one.

    A short search can overlook a strong move, then rate it far higher once it is
    on the board. The later search has looked deeper into that move, so it wins.
    Going backwards lets the correction reach the opponent's move before it too.
    """
    credited = list(lines)
    for ply in range(len(positions) - 1, 0, -1):
        choices, reply = credited[ply - 1], credited[ply][0]
        if 100 - win_pct(reply) - win_pct(choices[0]) <= 100 * BEST_MARGIN:
            continue
        move = positions[ply].peek().uci()
        played = Line(
            cp=None if reply.cp is None else -reply.cp,
            # The side to move after the played move is mated in `-reply.mate`, so this side mates in one more.
            mate=None if reply.mate is None else 1 - reply.mate,
            pv=[move, *reply.pv],
        )
        credited[ply - 1] = [played, *(choice for choice in choices if choice.pv[0] != move)]
    return credited


def evaluate(board: chess.Board, line: Line) -> Evaluation:
    if board.turn == chess.WHITE:
        return Evaluation(cp=line.cp, mate=line.mate, win_pct=win_pct(line))
    return Evaluation(
        cp=None if line.cp is None else -line.cp,
        mate=None if line.mate is None else -line.mate,
        win_pct=100 - win_pct(line),
    )


def move_facts(
    before: chess.Board,
    after: chess.Board,
    lines_before: list[Line],
    lines_after: list[Line],
    opponent_ep_loss: float,
    ply: int,
) -> MoveFacts:
    move = after.peek()
    best = lines_before[0]
    is_best = best.pv[0] == move.uci()
    ep_before = win_pct(best) / 100
    ep_after = 1 - win_pct(lines_after[0]) / 100

    lost = _captured_by_last_move(before)
    is_recapture = lost > 0 and before.is_capture(move) and before.peek().to_square == move.to_square

    return MoveFacts(
        ep_before=ep_before,
        # The two searches can disagree slightly about the engine's own choice; that is not a loss.
        ep_loss=0.0 if is_best else max(0.0, ep_before - ep_after),
        is_best=is_best,
        gap_to_second=ep_before - win_pct(lines_before[1]) / 100 if len(lines_before) > 1 else None,
        is_book=is_book(after, ply),
        is_forced=before.legal_moves.count() == 1,
        is_sacrifice=is_sacrifice(before, move, reply=lines_after[0], options=lines_before),
        offers_piece=offers_piece(before, move, options=lines_before),
        is_recapture=is_recapture,
        is_even_recapture=is_recapture and captured_value(before, move) >= lost,
        opponent_ep_loss=opponent_ep_loss,
    )


def _captured_by_last_move(board: chess.Board) -> int:
    """Value of the piece the opponent has just taken, or 0."""
    if not board.move_stack:
        return 0
    earlier = board.copy()
    move = earlier.pop()
    return captured_value(earlier, move)
