"""Everything around Maia that works without it. The network itself is tested in test_maia.py."""

import chess
import pytest

from app.analysis import human_model
from app.analysis.human_model import Prediction, lichess_rating, load_human_model, predict_move
from app.coach.factsheet import human_facts
from app.config import Settings
from tests.analyzed import FakeHumanModel, analyzed, ply_of


@pytest.mark.parametrize(
    ("rating", "time_class", "lichess"),
    [
        (1000, "blitz", 1425),
        (1250, "blitz", 1590),
        (920, "bullet", 1425),
        (1255, "rapid", 1425),
        (1255, "daily", 1425),
        (594, "rapid", 922),
        (100, "bullet", 683),
        (3400, "blitz", 3000),
    ],
)
def test_chesscom_ratings_become_lichess_blitz_ratings(rating, time_class, lichess):
    assert lichess_rating(rating, time_class) == pytest.approx(lichess, abs=3)


def test_a_higher_rating_never_becomes_a_lower_one():
    for time_class in ("bullet", "blitz", "rapid"):
        converted = [lichess_rating(rating, time_class) for rating in range(100, 3600, 10)]
        assert converted == sorted(converted)


def prediction(played_prob=0.31, **weights) -> Prediction:
    return Prediction(
        rating_used=1400,
        played_prob=played_prob,
        top_move=chess.Move.from_uci("d4e5"),
        top_prob=0.66,
        weights={chess.parse_square(square): weight for square, weight in weights.items()},
    )


def test_heat_is_relative_to_the_strongest_square_and_leaves_out_what_speaks_against_the_move():
    heat = prediction(c3=1.0, e4=4.0, d8=-2.0, g7=0.0).heat

    assert heat == {chess.E4: 1.0, chess.C3: 0.25}
    assert list(heat) == [chess.E4, chess.C3], "strongest first"


def test_top_squares_are_few_and_weigh_a_lot():
    assert prediction(a1=4, b1=3, c1=2, d1=1).top_squares == [chess.A1, chess.B1, chess.C1]
    assert prediction(a1=4, b1=1.5).top_squares == [chess.A1]


def test_an_unusual_move_has_no_heatmap():
    unusual = prediction(played_prob=0.04, e4=4.0)

    assert unusual.is_unusual
    assert unusual.heat == {} and unusual.top_squares == []


def test_both_players_are_judged_at_their_own_level():
    game, model = analyzed("rapid_594"), FakeHumanModel()
    for move in ("10.Nd5", "10...exd4"):
        predict_move(model, game.game, game.positions, ply_of(game, move))

    white, black = lichess_rating(594, "rapid"), lichess_rating(2100, "rapid")
    assert model.asked == [("Nd5", white, black), ("exd4", black, white)]


def test_a_forced_move_is_not_predicted():
    game, model = analyzed("century"), FakeHumanModel()
    forced = next(move.ply for move in game.review.moves if move.classification.value == "forced")

    assert predict_move(model, game.game, game.positions, forced) is None
    assert model.asked == []


def facts(model: FakeHumanModel, move: str = "11.Nxf6+") -> dict:
    game = analyzed("rapid_594")
    ply = ply_of(game, move)
    return human_facts(game, ply, predict_move(model, game.game, game.positions, ply))


def test_the_fact_sheet_says_what_players_of_this_level_do():
    block = facts(FakeHumanModel(0.357, f6=4.9, d5=2.7, d8=0.6))

    assert (block["rating_used"], block["played_prob"], block["top_squares"]) == (922, 0.357, ["f6", "d5"])
    assert block["in_words"] == [
        "About 36% of players at White's level would play Nxf6+ here.",
        "Their most common choice is Nxc7 (about 44%).",
        "What catches their eye most is Black's knight on f6.",
    ], "the moved knight on d5 goes without saying"


def test_an_unusual_move_is_called_unusual_and_not_explained():
    block = facts(FakeHumanModel(0.002, f6=4.9), "10.Nd5")

    assert block["top_squares"] == []
    assert block["in_words"][0] == "Nd5 is an unusual move for players at White's level: fewer than 1% of them would play it."
    assert block["in_words"][1].startswith("Their most common choice is ")
    assert len(block["in_words"]) == 2


def test_it_is_off_by_default():
    assert load_human_model(Settings(_env_file=None)) is None


def test_a_missing_installation_turns_it_off_with_a_message(caplog, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "app.analysis.maia", None)
    caplog.set_level("ERROR", human_model.logger.name)
    monkeypatch.setattr(human_model.logger, "propagate", True)

    assert load_human_model(Settings(_env_file=None, maia_enabled=True)) is None
    assert "Maia could not be loaded" in caplog.text
