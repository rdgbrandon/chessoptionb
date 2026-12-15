import chess
import pytest

from app.analysis.words import describe_move, purposes


def board_after(moves: str) -> chess.Board:
    board = chess.Board()
    for san in moves.split():
        board.push_san(san)
    return board


@pytest.mark.parametrize(
    ("board", "san", "words"),
    [
        (board_after("e4 e5"), "Nf3", "White's knight on g1 moves to f3"),
        (board_after("e4 d5"), "exd5", "White's pawn on e4 takes Black's pawn on d5"),
        (board_after("e4 e5 Nf3 Nc6 Bb5 d6"), "Bxc6+", "White's bishop on b5 takes Black's knight on c6, giving check"),
        (board_after("f3 e5 g4"), "Qh4#", "Black's queen on d8 moves to h4, checkmate"),
        (board_after("e4 a6 e5 d5"), "exd6", "White's pawn on e5 takes Black's pawn en passant, landing on d6"),
        (board_after("e4 e5 Nf3 Nc6 Bc4 Bc5"), "O-O", "White's king castles kingside"),
        (chess.Board("7k/P7/8/8/8/8/8/K7 w - - 0 1"), "a8=Q+", "White's pawn on a7 moves to a8 and becomes a queen, giving check"),
    ],
)
def test_moves_are_described_with_owners(board, san, words):
    assert describe_move(board, board.parse_san(san)) == words


@pytest.mark.parametrize(
    ("moves", "san", "purpose"),
    [
        ("e4 d5 exd5 Qxd5", "Nc3", "attacks Black's queen on d5"),
        ("e4 d5 exd5 Qxd5", "Nc3", "develops White's knight"),
        ("e4 e5 Nf3", "Nc6", "protects Black's pawn on e5"),
        ("e4 d5", "exd5", "captures the piece that moved last"),
        ("e4 e5 Nf3 Nc6 Bb5 a6", "Ba4", "moves White's bishop away from an attack"),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5", "O-O", "brings White's king to safety"),
        ("e4 e5 Qh5 Nc6 Qxf7+", "Kxf7", "gets out of check"),
        ("", "e4", "places White's pawn in the center"),
    ],
)
def test_purposes(moves, san, purpose):
    board = board_after(moves)
    assert purpose in purposes(board, board.parse_san(san))


def test_a_protected_pawn_is_no_target():
    board = board_after("e4 e5 Nf3 Nc6")
    assert not any(purpose.startswith("attacks") for purpose in purposes(board, board.parse_san("Bc4")))
