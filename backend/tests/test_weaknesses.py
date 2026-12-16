"""Why a move was an error, in positions from real games with Stockfish's lines."""

import chess
import pytest

from app.analysis.records import record_moves
from app.analysis.weaknesses import Weakness, find_weaknesses
from app.engine.stockfish import Line
from tests.analyzed import analyzed, ply_of


def line(board: chess.Board, moves: str, cp: int | None = 0, mate: int | None = None) -> Line:
    walk = board.copy()
    return Line(cp=None if mate else cp, mate=mate, pv=[walk.push_san(san).uci() for san in moves.split()])


def weaknesses(fen: str, played: str, best: str, reply: str, best_mate=None, reply_mate=None) -> list[str]:
    before = chess.Board(fen)
    after = before.copy()
    after.push_san(played)
    return find_weaknesses(before, after, line(before, best, mate=best_mate), line(after, reply, mate=reply_mate))


@pytest.mark.parametrize(
    ("fen", "played", "best", "reply", "expected"),
    [
        (  # A knight takes a pawn that is protected.
            "r1bqkb1r/pppp1ppp/2n2n2/4P3/2Bp4/5N2/PPP2PPP/RNBQK2R b KQkq - 0 5",
            "Nxe5", "d5 Bb5 Ne4 Nxd4 Bc5", "Nxe5 Qe7", [Weakness.HANGING_PIECE],
        ),
        (  # Qa4+ attacks the king and the bishop on g4.
            "rn1qkbnr/pp2pppp/8/2p1P3/6b1/2N2N2/PP1PBPPP/R1BQK2R b KQkq - 2 6",
            "e6", "Nc6 O-O e6 Qa4 Bxf3", "Qa4+ Nc6 Qxg4 Qd7 Qe4 Nge7", [Weakness.ALLOWED_FORK],
        ),
        (  # Nc3 attacks the queen and the rook on b1.
            "1rbq1rk1/pp3pbp/6p1/3n4/3N4/1P2P1P1/P4PBP/1RBQ1RK1 b - - 0 15",
            "a6", "Nc3 Qc2 Nxb1 Qxb1 Bd7", "Nf3 Nf6", [Weakness.MISSED_FORK],
        ),
        (  # Be3 pins the queen on d2 to the king on c1.
            "r2qk2r/ppp2p1p/6p1/2bPp2n/2P1Pp2/2NB1P2/PP1Q3P/2K3RR w kq - 4 16",
            "Rg2", "Re1 O-O Kb1 Qe7 a3", "Be3 c5 Bxd2+ Rxd2 Kf8 c6", [Weakness.ALLOWED_PIN],
        ),
        (  # The rook on d2 is free.
            "6k1/5p2/p5pQ/1p6/2b5/6PP/1P1r2PK/8 w - - 1 39",
            "g4", "Qxd2 f5 Qc3 Bd5 b4", "Rxb2 h4", [Weakness.MISSED_FREE_PIECE],
        ),
        (  # Bd6 traps the rook behind the queen: no simple name for it, but it costs a rook for a bishop.
            "rn3rk1/ppq3pp/4bpn1/2p5/5B2/1NP1P3/PP2BPPP/R2QK2R b KQ - 1 14",
            "Qe7", "Nxf4 exf4", "Bd6 Qf7 Bxf8 Qxf8 Qc2 Nc6", [Weakness.LOST_MATERIAL],
        ),
        (  # f4 chases the rook, which Nc5 then wins for a knight.
            "2r1r1k1/pp1q3p/6p1/3p1p2/4n3/2P1R2P/PPN1QPP1/4R1K1 b - - 1 24",
            "Kf7", "f4 Rd3 Nc5 Qd2 Nxd3", "Qd3 b6 h4 Nf6 Nd4 Re4", [Weakness.MISSED_MATERIAL],
        ),
    ],
)
def test_names_the_reason(fen, played, best, reply, expected):
    assert weaknesses(fen, played, best, reply) == expected


def test_a_mate_is_not_called_a_fork():
    """Rbg7# also attacks two pawns, but that is not what matters."""
    fen = "4r1k1/pR5R/1p2p1p1/8/5b2/BKN5/PP1r3P/8 b - - 3 29"
    assert weaknesses(fen, "Rxh2", "Be5 Rxa7 g5 Rhe7 Rxe7", "Rbg7#", reply_mate=1) == [Weakness.ALLOWED_MATE]


def test_mate_on_the_back_rank():
    fen = "6k1/ppqb2pp/2p3n1/8/8/2BP1QPP/PPP2P1b/4R2K b - - 0 23"
    found = weaknesses(fen, "Bxh3", "Bxg3 Qxg3 Qxg3 fxg3 Bxh3", "Re8+ Nf8 Qxf8#", reply_mate=2)
    # The bishop on h2 was in danger as well.
    assert found == [Weakness.IGNORED_THREAT, Weakness.BACK_RANK, Weakness.ALLOWED_MATE]


def test_missed_mate():
    fen = "r1b1k3/p5Rp/2p5/1pn1p1B1/8/3P4/PPP3PP/5R1K w - - 0 21"
    assert Weakness.MISSED_MATE in weaknesses(fen, "Bd8", "Re7+ Kd8 Rf8#", "Ne6 Rg8+ Kd7 Rf7+ Kd6", best_mate=2)


def test_who_is_mated_anyway_allowed_nothing():
    fen = "4r1k1/pR5R/1p2p1p1/8/5b2/BKN5/PP1r3P/8 b - - 3 29"
    assert Weakness.ALLOWED_MATE not in weaknesses(fen, "Rxh2", "Be5", "Rbg7#", best_mate=-3, reply_mate=1)


@pytest.mark.parametrize(
    ("move", "expected"),
    [
        ("10.Nd5", [Weakness.IGNORED_THREAT]),  # The bishop on f4 was in danger before.
        ("13.Nxe5", []),  # Takes a knight and is taken back: a bad trade, but nothing was left hanging.
        ("14...c5", [Weakness.MISSED_FREE_PIECE]),
    ],
)
def test_recorded_errors(move, expected):
    game = analyzed("rapid_594")
    ply = ply_of(game, move)
    records = record_moves(game.game, game.positions, game.lines, white=ply % 2 == 1)
    assert next(record for record in records if record.ply == ply).weaknesses == expected


def test_a_record_for_every_own_move():
    game = analyzed("rapid_594")
    white, black = (record_moves(game.game, game.positions, game.lines, side) for side in (True, False))

    assert [record.ply for record in white + black] == [*range(1, game.plies + 1, 2), *range(2, game.plies + 1, 2)]
    for record in white + black:
        reviewed = game.review.moves[record.ply - 1]
        assert (record.classification, record.ep_loss) == (reviewed.classification, reviewed.ep_loss)
    assert {record.low_on_time for record in white + black} == {None}, "the recorded game has no clock times"
