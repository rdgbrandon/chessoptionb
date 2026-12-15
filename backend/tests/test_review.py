"""Whole games with recorded Stockfish output: the labels a chess player would expect."""

import json
from functools import lru_cache
from pathlib import Path

import chess
import pytest

from app.analysis.openings import is_book
from app.analysis.review import GameReview, credit_played_moves, game_positions, review_game
from app.engine.stockfish import LINES, Line

GAMES = json.loads((Path(__file__).parent / "fixtures" / "games.json").read_text(encoding="utf-8"))


@lru_cache
def review(name: str) -> tuple[list[chess.Board], GameReview]:
    positions = game_positions(GAMES[name]["pgn"])
    return positions, review_game(positions, [LINES.validate_python(lines) for lines in GAMES[name]["lines"]])


def label(name: str, move: str) -> str:
    """The class of a move written like "17...Be6" or "11.Bg5"."""
    positions, result = review(name)
    for before, after, reviewed in zip(positions, positions[1:], result.moves):
        dots = "." if before.turn == chess.WHITE else "..."
        if f"{before.fullmove_number}{dots}{before.san(after.peek())}" == move:
            return reviewed.classification
    raise LookupError(move)


@pytest.mark.parametrize(
    ("game", "move", "expected"),
    [
        # Morphy at the opera, 1858
        ("opera", "1.e4", "book"),
        ("opera", "9...b5", "mistake"),
        ("opera", "16...Nxb8", "forced"),
        # Byrne vs Fischer, 1956, "The Game of the Century"
        ("century", "11.Bg5", "blunder"),
        ("century", "11...Na4", "brilliant"),
        ("century", "17...Be6", "brilliant"),
        ("century", "18.Bxb6", "mistake"),
        # A rapid game by a 594-rated player
        ("rapid_594", "10.Nd5", "blunder"),
        ("rapid_594", "10...exd4", "miss"),
        ("rapid_594", "14.c3", "blunder"),
        ("rapid_594", "15.cxd4", "mistake"),  # was already losing: nothing to miss
    ],
)
def test_hand_checked_moves(game, move, expected):
    assert label(game, move) == expected


def test_a_sacrifice_in_a_won_position_is_not_brilliant():
    # The second-best move also wins, by a margin right at the edge of "Great".
    assert label("opera", "16.Qb8+") in {"best", "great"}


def test_winners_of_the_classics_played_more_accurately():
    opera, century = review("opera")[1].accuracy, review("century")[1].accuracy
    assert opera["white"] > 95 > opera["black"]
    assert century["black"] > 95 > century["white"]


def test_evaluations_are_from_whites_side():
    _, century = review("century")
    assert century.moves[-1].evaluation.mate == 0
    assert century.moves[-1].evaluation.win_pct == 0, "black has checkmated"
    assert review("opera")[1].moves[-1].evaluation.win_pct == 100


def test_best_move_is_given_for_the_position_before_the_move():
    positions, century = review("century")
    for before, reviewed in zip(positions, century.moves):
        assert chess.Move.from_uci(reviewed.best.uci) in before.legal_moves


def test_lines_can_be_played_on_the_board():
    positions, game = review("rapid_594")
    for before, after, reviewed in zip(positions, positions[1:], game.moves):
        assert reviewed.best.line[0] == reviewed.best.uci == reviewed.good_moves[0]
        for start, line in ((before, reviewed.best.line), (after, reviewed.continuation)):
            board = start.copy()
            for uci in line:
                board.push(board.parse_uci(uci))
    assert game.moves[18].continuation[0] == "f6d5", "10.Nd5 Nxd5"


def test_a_move_the_engine_found_only_afterwards_becomes_the_best_move():
    positions = game_positions("1. e4 e5 2. Nf3 *")
    level = [Line(cp=20, pv=["g1f3"])]
    lines = [level, level, [Line(cp=10, pv=["b1c3"]), Line(cp=0, pv=["g1f3"])], [Line(cp=-300, pv=["b8c6"])]]
    credited = credit_played_moves(positions, lines)
    assert [(line.cp, line.pv) for line in credited[2]] == [(300, ["g1f3", "b8c6"]), (10, ["b1c3"])]
    assert credited[1] == level, "1...e5 is worse than it looked, so there is nothing to credit"

    lines[3] = [Line(cp=-15, pv=["b8c6"])]
    assert credit_played_moves(positions, lines) == lines, "small disagreements are engine noise"

    lines[3] = [Line(mate=-2, pv=["b8c6"])]
    assert credit_played_moves(positions, lines)[2][0].mate == 3


def test_book_matches_positions_not_move_order():
    board = chess.Board()
    for san in ["Nf3", "d5", "d4"]:  # reaches 1. d4 d5 2. Nf3
        board.push_san(san)
    assert is_book(board, ply=3)
    assert not is_book(board, ply=21), "theory counts only in the first 20 plies"
