import chess
import pytest

from app.analysis.motifs import find_motifs


def test_quiet_positions_have_no_motifs():
    assert find_motifs(chess.Board()) == []
    assert find_motifs(chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")) == []


@pytest.mark.parametrize(
    ("fen", "motif"),
    [
        ("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1", "black_knight_on_d5_hanging"),
        ("4k3/4r3/8/8/8/8/4N3/4K3 w - - 0 1", "white_knight_on_e2_pinned_to_king"),
        ("r3k3/2N5/8/8/8/8/8/4K3 b - - 0 1", "white_knight_on_c7_forks_black_rook_on_a8_and_black_king_on_e8"),
        ("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1", "white_king_in_check_by_black_rook_on_e2"),
        ("3R2k1/5ppp/8/8/8/8/8/4K3 b - - 0 1", "black_king_checkmated_by_white_rook_on_d8"),
        ("6k1/5ppp/8/8/8/8/8/3RK3 w - - 0 1", "black_king_on_g8_back_rank_weak_to_white_rook_on_d1"),
        # The b6 pawn shuts the bishop in, and the king comes to collect it.
        ("8/Bkp5/1p6/8/8/8/5PPP/6K1 w - - 0 1", "white_bishop_on_a7_trapped"),
    ],
)
def test_motif_is_named_with_its_squares(fen, motif):
    assert motif in find_motifs(chess.Board(fen))


@pytest.mark.parametrize(
    ("mate_in", "expected"),
    [(2, ["white_mates_in_2"]), (-3, ["black_mates_in_3"]), (4, []), (None, [])],
)
def test_mate_threat_comes_from_the_engine(mate_in, expected):
    assert find_motifs(chess.Board(), mate_in) == expected


def test_piece_with_a_safe_square_is_not_trapped():
    motifs = find_motifs(chess.Board("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1"))
    assert not any("trapped" in motif for motif in motifs)


def test_luft_removes_the_back_rank_weakness():
    motifs = find_motifs(chess.Board("6k1/5pp1/7p/8/8/8/8/3RK3 w - - 0 1"))
    assert not any("back_rank" in motif for motif in motifs)


def test_guarded_back_rank_is_not_weak():
    motifs = find_motifs(chess.Board("r5k1/5ppp/8/8/8/8/8/3RK3 w - - 0 1"))
    assert not any("back_rank" in motif for motif in motifs)
