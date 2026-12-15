import json

import chess
import pytest

from app.analysis.key_moments import key_moments
from app.analysis.phase import phase_of
from app.coach.factsheet import game_sheet, move_sheet
from app.coach.student_view import motif_in_words, student_view
from tests.analyzed import analyzed, ply_of


def sheet(name: str, move: str, student_is_white: bool = True) -> dict:
    game = analyzed(name)
    return move_sheet(game, ply_of(game, move), student_is_white)


def test_a_blunder_comes_with_its_refutation_and_the_better_move():
    facts = sheet("rapid_594", "10.Nd5")

    assert facts["classification"] == "Blunder"
    assert facts["played"]["in_words"] == "White's knight on c3 moves to d5"
    assert facts["best"]["san"] == "dxe5"
    assert facts["refutation"]["pv_san"][:2] == ["Nd5", "Nxd5"]
    assert facts["refutation"]["material_change"] == "loses material worth 3 pawns"
    assert facts["left_unsolved"] == ["white_bishop_on_f4_hanging"]
    assert facts["eval_before"]["win_pct"] - facts["eval_after"]["win_pct"] == pytest.approx(100 * facts["ep_loss"], abs=1)


def test_key_points_of_a_blunder_say_what_goes_wrong_and_what_was_better():
    points = " ".join(sheet("rapid_594", "10.Nd5")["key_points"])

    assert "White's bishop on f4 was already in danger, because Black's pawn on e5 can take it" in points
    assert "Black's best reply is Nxd5: Black's knight on f6 takes White's knight on d5." in points
    assert "dxe5 was better: White's pawn on d4 takes Black's pawn on e5." in points


def test_key_points_of_a_brilliant_move_name_the_sacrifice():
    facts = sheet("century", "17...Be6", student_is_white=False)

    assert facts["is_sacrifice"] is True
    assert any("Black's queen on b6 is left to be taken" in point for point in facts["key_points"])
    assert not any("was better" in point for point in facts["key_points"])


def test_a_miss_points_at_the_opponents_error():
    assert sheet("rapid_594", "10...exd4")["key_points"][0].startswith("White's last move, Nd5, was an error")


def test_losing_a_piece_by_mistake_is_not_a_sacrifice():
    assert sheet("rapid_594", "10.Nd5")["is_sacrifice"] is False


def test_the_best_move_has_no_better_one():
    facts = sheet("opera", "16.Qb8+")
    assert facts["best"] == "the played move is the engine's first choice"
    assert facts["second_best"]["win_pct"] <= facts["eval_before"]["win_pct"]


@pytest.mark.parametrize("name", ["opera", "century", "rapid_594"])
def test_every_move_has_facts_for_both_sides(name):
    game = analyzed(name)
    for ply in range(1, game.plies + 1):
        for student_is_white in chess.COLORS:
            facts = move_sheet(game, ply, student_is_white)
            assert facts["key_points"]
            json.dumps(facts)


def test_facts_address_the_student():
    points = sheet("rapid_594", "10.Nd5")["key_points"]

    white, black = student_view(points, True), student_view(points, False)

    assert white[0].startswith("Your bishop on f4 was already in danger, because your opponent's pawn on e5")
    assert black[0].startswith("Your opponent's bishop on f4 was already in danger, because your pawn on e5")


def test_student_view_leaves_out_hidden_facts():
    assert student_view({"fen": "x", "list": [{"fen": "y", "san": "e4"}]}, True, frozenset({"fen"})) == {"list": [{"san": "e4"}]}


@pytest.mark.parametrize(
    ("motif", "words"),
    [
        ("white_knight_on_e5_pinned_to_king", "White's knight on e5 is pinned to the king"),
        ("black_queen_on_d8_hanging", "Black's queen on d8 is hanging"),
        ("white_mates_in_2", "White's checkmate in 2"),
    ],
)
def test_motifs_become_sentences(motif, words):
    assert motif_in_words(motif) == words


def test_key_moments_are_the_costliest_own_moves_in_game_order():
    game = analyzed("rapid_594")
    moments = key_moments(game.review, white=True)

    assert [game.moves_san[move.ply - 1] for move in moments] == ["Nd5", "Nxe5", "c3", "cxd4", "Be2"]
    others = [move.ep_loss for move in game.review.moves if move.ply % 2 == 1 and move not in moments]
    assert min(move.ep_loss for move in moments) >= max(others)


def test_a_book_move_is_no_key_moment_even_if_it_costs_something():
    review = analyzed("rapid_594").review.model_copy(deep=True)
    review.moves[0].ep_loss = 0.5
    assert review.moves[0].classification == "book"
    assert review.moves[0] not in key_moments(review, white=True)


def test_a_clean_game_is_filled_up_with_strong_moves():
    game = analyzed("century")
    labels = [move.classification for move in key_moments(game.review, white=False)]
    assert labels.count("brilliant") == 2


def test_game_sheet_names_the_costliest_moment_and_what_errors_share():
    facts = game_sheet(analyzed("rapid_594"), True)

    assert facts["result"] == "you lost by checkmate"
    assert facts["costliest_moment"].startswith("10. Nd5 in the opening: White's winning chances fell from")
    assert facts["patterns"][0] == (
        "4 of the 5 errors (Nd5, c3, cxd4, Be2) ignored a piece that was already in danger"
    )
    assert game_sheet(analyzed("rapid_594"), False)["result"] == "you won by checkmate"


@pytest.mark.parametrize(
    ("fen", "ply", "phase"),
    [
        (chess.STARTING_FEN, 1, "opening"),
        (chess.STARTING_FEN, 21, "middlegame"),
        ("4k3/8/8/8/8/8/4P3/R3K3 w - - 0 10", 19, "endgame"),
    ],
)
def test_phases(fen, ply, phase):
    assert phase_of(chess.Board(fen), ply) == phase
