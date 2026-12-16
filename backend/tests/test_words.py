import chess
import pytest

from app.analysis.words import describe_move, purposes, why_illegal
from tests.analyzed import analyzed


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


def board_with(fen: str) -> chess.Board:
    return chess.Board(f"{fen} 0 1")


@pytest.mark.parametrize(
    ("board", "san", "reason"),
    [
        (board_after("e4 e5 Ke2 d6"), "O-O", "White's king has already left e1"),
        (board_after("e4 e5 Ke2 d6 Ke1 d5"), "O-O", "White's king or rook has already moved"),
        (board_with("r3k2r/8/8/8/8/8/8/4K2R w Kkq -"), "O-O-O", "White's rook is no longer on a1"),
        (board_after("e4"), "O-O-O", "Black's knight on b8, Black's bishop on c8 and Black's queen on d8 are between"),
        (board_after("e4 e5 Nf3 Nc6"), "O-O", "White's bishop on f1 is between the king and the rook"),
        (board_with("4k3/8/8/8/4r3/8/8/R3K3 w Q -"), "O-O-O", "White's king is in check"),
        (board_with("3rk3/8/8/8/8/8/8/R3K3 w Q -"), "0-0-0", "White's king would pass d1, which Black's rook on d8 attacks"),
        (board_with("2r1k3/8/8/8/8/8/8/R3K3 w Q -"), "O-O-O+", "Black's rook on c8 attacks c1"),
        (board_after(""), "Ke2", "White's pawn on e2 is in the way"),
        (board_after(""), "Qh5", "White's queen cannot get to h5 in one move"),
        (board_after("e4 d5"), "d5", "White's pawn cannot get to d5 in one move"),
        (board_after("e4 d5 Nc3 a6"), "Ne2", "more than one piece could make it"),
        (board_after("e4 e5 Nc3 Bb4 d3 a6"), "Nd5", "White's king would be in check"),
        (board_with("4k3/8/8/8/8/3r4/8/4K3 w - -"), "Kd1", "Black's rook on d3 attacks d1"),
        (board_with("7k/P7/8/8/8/8/8/K7 w - -"), "a8", "which piece the pawn becomes"),
        (board_after(""), "hello", "not how a move is written"),
    ],
)
def test_illegal_moves_have_a_reason(board, san, reason):
    with pytest.raises(ValueError):
        board.parse_san(san)
    assert reason in why_illegal(board, san)


def test_every_illegal_move_in_a_game_has_a_reason():
    moves = ["O-O", "O-O-O", *(f"{piece}{square}" for piece in ("", *"NBRQK") for square in chess.SQUARE_NAMES)]
    for board in analyzed("century").positions[::4]:
        for san in moves:
            try:
                board.parse_san(san)
            except ValueError:
                assert why_illegal(board, san)
