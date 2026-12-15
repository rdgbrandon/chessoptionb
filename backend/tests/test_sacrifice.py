"""Known positions with recorded Stockfish 19 lines."""

import chess
import pytest

from app.analysis.material import exchange_gain
from app.analysis.sacrifice import is_sacrifice, offers_piece
from app.engine.stockfish import Line


def line(moves: str, **score) -> Line:
    return Line(pv=moves.split(), **(score or {"cp": 0}))


def check(function, fen, san, options, reply=None):
    board = chess.Board(fen)
    arguments = [board, board.parse_san(san)] + ([reply] if reply else [])
    return function(*arguments, options=options)


GREEK_GIFT = "rnbq1rk1/pppn1ppp/4p3/3pP3/1b1P4/2NB1N2/PPP2PPP/R1BQK2R w KQ - 0 1"
GREEK_GIFT_OPTIONS = [
    line("d3h7 g8h8 h7d3 d8e8 e1g1 f7f6 e5f6", cp=628),
    line("h2h4 f7f5 e1f1 b4c3 b2c3 c7c5 f3g5", cp=232),
    line("f3g5 h7h6 g5h7 c7c5 h7f8 d8f8 a2a3", cp=205),
]


def test_greek_gift_is_a_sacrifice_when_accepted():
    assert check(is_sacrifice, GREEK_GIFT, "Bxh7+", GREEK_GIFT_OPTIONS, line("g8h7 f3g5 h7g6 d1d3 f7f5"))


def test_greek_gift_is_still_an_offer_when_declined():
    declined = line("g8h8 h7d3 d8e8 e1g1 b4e7 c3b5 b8a6", cp=-619)
    assert not check(is_sacrifice, GREEK_GIFT, "Bxh7+", GREEK_GIFT_OPTIONS, declined)
    assert check(offers_piece, GREEK_GIFT, "Bxh7+", GREEK_GIFT_OPTIONS)


def test_queen_sacrifice_that_forces_mate():
    """Morphy's 16.Qb8+ in the Opera game."""
    fen = "4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 1 16"
    options = [
        line("b3b8 d7b8 d1d8", mate=2),
        line("b3c3 f7f6 c3c8 e8e7 g5e3 g7g6 c8c7", cp=428),
    ]
    assert check(is_sacrifice, fen, "Qb8+", options, line("d7b8 d1d8", mate=-1))


def test_normal_trade():
    fen = "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4"
    options = [line("b5a4 d7d6 d2d4 b7b5 a4b3 c6d4 f3d4", cp=36), line("b5c6 d7c6", cp=5)]
    assert not check(is_sacrifice, fen, "Bxc6", options, line("d7c6 e1g1 f7f6 d2d4 e5d4 f3d4 c6c5", cp=-15))
    assert not check(offers_piece, fen, "Bxc6", options)


def test_recapture():
    fen = "r1bqkbnr/1ppp1ppp/p1B5/4p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 0 4"
    options = [line("d7c6 e1g1 f7f6 d2d4 e5d4 f3d4 c6c5", cp=-15), line("b7c6 d2d4", cp=-59)]
    assert not check(is_sacrifice, fen, "dxc6", options, line("e1g1 c8g4 h2h3 h7h5 d2d3 d8f6 b1d2"))
    assert not check(offers_piece, fen, "dxc6", options)


def test_forced_loss_is_not_a_sacrifice():
    """The bishop on c6 forks queen and rook, so every queen move loses the exchange."""
    fen = "4r1k1/r2q1pbp/1pB3p1/1P3p2/2Pp4/p2P2P1/4PP1P/R2Q1RK1 b - - 1 22"
    options = [
        line("d7e7 c6e8 e7e8 f1e1 h7h5 a1a2 h5h4", cp=-125),
        line("d7d8 c6e8 d8e8 f1e1 h7h5 a1a2 h5h4", cp=-125),
    ]
    reply = line("c6e8 e7e8", cp=144)
    assert not check(is_sacrifice, fen, "Qe7", options, reply)
    assert check(is_sacrifice, fen, "Qe7", [], reply), "only the alternatives show that the loss was forced"


def test_a_piece_won_back_just_past_the_lookahead_is_a_trade():
    """9.O-O: after 12.c5 White still has dxe5 to come, so no piece is lost."""
    fen = "r1bqr1k1/1pp2ppp/p1nbpn2/3p4/2PP4/1PN1PN2/PB2BPPP/R2QK2R w KQ - 1 9"
    options = [
        line("c4c5 d6f8 a1c1 b7b6 a2a3 c6e7 c3a4", cp=43),
        line("d1c2 d5c4 b3c4 e6e5 d4e5 c6e5 e1c1", cp=26),
        line("e1g1 d5c4", cp=24),
    ]
    reply = line("d5c4 b3c4 e6e5 f3e5 c6e5 c4c5 e5c4 c5d6 c4b2 d1b3", cp=-18)
    assert not check(is_sacrifice, fen, "O-O", options, reply)


def test_the_sacrifice_is_the_move_that_offers_the_piece():
    """24...Bh4 prepares the perpetual check; 25...Bxf2+ gives up the bishop for it."""
    before = "6k1/1Q3p2/5bpp/2p2n2/8/2P4P/PP1q1PP1/R5K1 b - - 0 24"
    reply = line("a1f1 h4f2 f1f2 d2e1 f2f1 e1e3 f1f2", cp=0)
    assert not check(is_sacrifice, before, "Bh4", [line("g8g7 a1f1", cp=18), line("f5d6 b7b8", cp=17)], reply)

    after = "6k1/1Q3p2/6pp/2p2n2/7b/2P4P/PP1q1PP1/5RK1 b - - 2 25"
    reply = line("f1f2 d2e1 f2f1 e1e3 g1h2 e3e5 h2h1", cp=0)
    assert check(is_sacrifice, after, "Bxf2+", [line("h6h5 b7b8", cp=0), line("g8g7 b7b5", cp=0)], reply)


def test_an_alternative_without_a_line_is_judged_by_its_position():
    """The knight on a5 is lost whatever Black plays, but the engine gave no line after 57...Kg4."""
    fen = "8/8/6p1/n1R2k2/K1P2b2/8/8/8 b - - 0 57"
    options = [line("f5e4 a4a5 g6g5 c5g5", cp=-29), line("f5g4", cp=-35), line("f5f6 c5a5 g6g5", cp=-41)]
    assert not check(is_sacrifice, fen, "Ke4", options, line("a4a5 g6g5 c5c8 g5g4 c4c5 g4g3 c8g8", cp=18))


def test_giving_up_a_piece_for_a_pawn_about_to_promote_is_not_a_sacrifice():
    fen = "8/8/2P5/1K6/5b2/5k2/R5p1/8 w - - 0 63"
    options = [line("a2g2 f3g2 b5c5", cp=0), line("a2a1 f4h2 a1a3 f3e4", cp=0), line("a2a3 f3e4 a3a1", cp=0)]
    reply = line("f3g2 b5c4 g2f3 c4d5 f4c7 d5d4", cp=0)
    assert not check(is_sacrifice, fen, "Rxg2", options, reply)
    assert not check(offers_piece, fen, "Rxg2", options)


@pytest.mark.parametrize(
    ("fen", "square", "gain"),
    [
        ("4k3/8/8/3n4/8/8/8/3RK3 w - - 0 1", "d5", 3),  # undefended knight
        ("4k3/8/4p3/3n4/8/8/8/3RK3 w - - 0 1", "d5", 0),  # defended by a pawn: not worth a rook
        ("3rk3/8/8/3n4/8/8/3R4/3RK3 w - - 0 1", "d5", 3),  # the second rook joins in from behind
        ("4k3/8/2n5/3p4/4P3/8/8/4K3 w - - 0 1", "d5", 1),
        ("8/8/8/3k4/3n4/4K3/8/8 w - - 0 1", "d4", 0),  # the king may not take a protected piece
        ("3r4/8/8/3p4/8/1B6/k7/3K4 w - - 0 1", "d5", 0),
    ],
)
def test_exchange_gain(fen, square, gain):
    assert exchange_gain(chess.Board(fen), chess.parse_square(square)) == gain


def test_a_piece_pinned_to_its_king_cannot_capture():
    board = chess.Board("4r1k1/8/8/8/5p2/4N3/8/4K3 w - - 0 1")
    board.set_piece_at(chess.D5, chess.Piece.from_symbol("n"))
    assert exchange_gain(board, chess.D5) == 0
