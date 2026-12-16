"""Answers with invented content have to be caught, and true ones have to pass."""

import chess
import pytest

from app.analysis.human_model import predict_move
from app.coach.factsheet import game_sheet, human_facts, move_sheet
from app.coach.student_view import student_view
from app.coach.validator import Grounding, check, sentences
from tests.analyzed import FakeHumanModel, analyzed, ply_of


def grounding(move: str = "10.Nd5", name: str = "rapid_594", student_is_white: bool = True) -> Grounding:
    game = analyzed(name)
    result = Grounding(student_is_white)
    result.add_game_moves(game.moves_san)
    result.add_facts(move_sheet(game, ply_of(game, move), student_is_white))
    return result


def problems(text: str, facts: Grounding | None = None) -> list[str]:
    found = check(text, facts or grounding())
    return found.unverified_moves + found.unverified_claims


@pytest.mark.parametrize(
    "answer",
    [
        "You played Nd5, but your opponent simply takes it with Nxd5.",
        "Instead, 10. dxe5 wins a pawn and keeps your bishop on f4 safe.",
        "Your opponent's pawn on e5 can take your bishop on f4.",
        "Your bishop on f4 is hanging.",
        "This blunder leaves you with a 7% chance to win.",
        "Always check that your pieces are safe before you attack.",
        "Your knight is not pinned, and there is no fork.",
        "After the knight takes on d5, your bishop is in danger.",
    ],
)
def test_true_statements_pass(answer):
    assert problems(answer) == []


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("Better was Qh5, with a quick attack.", "Qh5"),
        ("You should castle with O-O-O.", "O-O-O"),
        ("The engine wanted d1h5 here.", "d1h5"),
        ("Play queen to h5 and attack.", "queen to h5"),
        ("Your weak square is h8.", "h8"),
        ("Then you push h4 and win.", "h4"),
        ("Your queen on e5 is strong.", "Your queen on e5"),
        ("This is a fork.", "fork"),
        ("Your knight is pinned.", "pinned"),
        ("You fall for a skewer.", "skewer"),
        ("This brilliant idea works.", "brilliant"),
        ("It ends in checkmate.", "checkmate"),
        ("The bishop gives a check.", "gives a check"),
        ("Your winning chances are 88%.", "88%"),
        ("You have a seven percent chance.", "“seven percent” instead of digits"),
        ("You cannot castle because your king has already moved.", "king has already moved"),
        ("You can't castle here.", "can't castle"),
        ("Castling kingside is not legal.", "castling kingside is not legal"),
        ("The key points say so.", "the phrase “key points”"),
        ("This attacks my bishop.", "the phrase “my bishop”"),
    ],
)
def test_invented_statements_are_caught(answer, problem):
    assert problem in problems(answer)


def test_pieces_belong_to_the_right_player():
    assert problems("Your opponent's bishop on f4 is in danger.") == ["Your opponent's bishop on f4"]
    black = grounding(student_is_white=False)
    assert problems("Your opponent's bishop on f4 is in danger.", black) == []
    assert problems("Your bishop on f4 is in danger.", black) == ["Your bishop on f4"]


def test_winning_chances_belong_to_the_right_player():
    assert problems("Your winning chances drop to 7%.") == []
    assert problems("Your opponent's winning chances rise to 93%.") == []
    assert problems("Your winning chances rise to 93%.") == ["93%"]
    assert problems("This gives you 93% winning chances.") == ["93%"]
    assert problems("It offers a 93% chance to win for you.") == ["93%"]
    assert problems("It leaves your opponent with a 7% chance to win.") == ["7%"]
    assert problems("Their winning chances rise to 93%.") == []
    assert problems("It leaves your opponent with 93% winning chances while you reach 7%.") == []


def test_in_a_summary_numbers_belong_to_their_move():
    facts = Grounding(True)
    facts.add_facts(game_sheet(analyzed("rapid_594"), True))

    assert problems("10. Nd5 dropped your winning chances from 51% to 7%.", facts) == []
    assert problems("13. Nxe5 dropped your winning chances from 51% to 7%.", facts) == ["51%", "7%"]
    earlier = "Your costliest moment was 13. Nxe5. "
    assert check("Your chances fell to 7%.", facts, earlier).unverified_claims == ["7%"]
    assert check("Your accuracy was 90.8%.", facts, earlier).passed


def test_only_a_blunder_is_called_a_blunder():
    assert problems("This was a blunder.") == []
    assert problems("This was a blunder.", grounding("13.Nxe5")) == ["blunder"]


def test_notation_may_differ():
    facts = Grounding()
    facts.add_moves(["Nxd5+", "O-O"])
    assert problems("After Nd5 comes 0-0.", facts) == []


def human_grounding(played_prob: float = 0.36) -> Grounding:
    """11.Nxf6+ by a player for whom the knight on f6 (and their own on d5) catches the eye."""
    facts, game = grounding("11.Nxf6+"), analyzed("rapid_594")
    ply = ply_of(game, "11.Nxf6+")
    prediction = predict_move(FakeHumanModel(played_prob, f6=4.9, d5=1.7), game.game, game.positions, ply)
    facts.add_facts({"human_model": human_facts(game, ply, prediction)})
    return facts


@pytest.mark.parametrize(
    "answer",
    [
        "About 36% of players at your level would play Nxf6+ here.",
        "Players at your level are often drawn to the knight on f6.",
        "Many players at your level go for Nxf6+, because the knight on f6 catches their eye.",
        "About 36% of players at your level would play Nxf6+, because they see the knight on f6.",
        "Most of them prefer Nxc7 (44%).",
        "About 36% of players at your level would play this move, though their most common choice is Nxc7.",
        "About 36% of players at your level would play here, while most choose Nxc7.",
        "While 44% of players at your level choose Nxc7, only 36% play this one.",
        "A game can be drawn even when one side is ahead.",
    ],
)
def test_what_players_of_this_level_do_may_be_said(answer):
    assert problems(answer, human_grounding()) == []


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("About 80% of players at your level would play this.", "80%"),
        ("Players at your level are drawn to the pawn on d4.", "d4 as something that catches players’ eyes"),
        ("The bishop on g7 catches their eye.", "g7 as something that catches players’ eyes"),
        ("Players at your level would play this because they see the rook on e8.", "e8 as something"),
        ("About 44% of players at your level would play Nxf6+.", "44%"),
        ("About 36% of players at your opponent's level would play this.", "by the other player"),
        ("The human model says that 36% would play this.", "human model"),
        ("You were drawn to the knight on f6.", "You were drawn"),
        ("The knight on f6 caught your eye.", "caught your eye"),
    ],
)
def test_only_the_squares_and_shares_of_the_human_model_count(answer, problem):
    assert any(problem in found for found in problems(answer, human_grounding()))


def test_the_share_of_players_is_not_a_winning_chance():
    assert "36%" in problems("Your winning chances are 36%.", human_grounding())


def test_nothing_is_known_about_other_players_without_the_human_model():
    for answer in ("Players at your level often miss this.", "Many are tempted by this capture."):
        assert problems(answer, grounding("11.Nxf6+"))


def test_the_squares_behind_an_unusual_move_explain_nothing():
    assert problems("Players at your level are drawn to the knight on f6.", human_grounding(played_prob=0.01))


def test_other_moves_of_the_game_need_their_number():
    assert problems("Later, 23. Be2 was another error.") == []
    assert problems("Your opponent answered 10... exd4.") == []
    assert problems("Better was Be2.") == ["Be2"], "played 13 moves later, which says nothing about this position"
    assert problems("Later, 22. Be2 was another error.") == ["Be2"]


def test_a_move_in_a_fact_can_be_written_out_in_words():
    facts = Grounding()
    facts.add_facts({"key_points": ["The engine likes Rd1 about equally."]})
    assert problems("The engine also likes moving your rook to d1.", facts) == []
    assert problems("The engine thinks moving to d1 is about as good.", facts) == []
    assert problems("The engine thinks moving to e1 is about as good.", facts) == ["e1"]


def test_castling_rights_come_from_the_facts():
    facts = Grounding()
    facts.add_facts({"key_points": ["O-O is not a legal move here, because White's king has already left e1."]})
    assert problems("You cannot castle, because your king has already moved.", facts) == []
    assert problems("Your rook has moved to c1.", Grounding()) == ["c1"], "no claim about castling"


def test_a_promoted_pawn_is_a_new_piece():
    facts = Grounding(student_is_white=False)
    facts.add_facts({"key_points": ["f1=Q: Black's pawn on f2 moves to f1 and becomes a queen."]})
    assert problems("You now have a new piece, your queen on f1.", facts) == []
    assert problems("Your rook on f1 is strong.", facts) == ["Your rook on f1"]


def test_tool_results_extend_what_may_be_said():
    facts = grounding()
    assert problems("Try Qh5 here.", facts) == ["Qh5"]
    facts.add_facts({"moves_san": ["Qh5"], "key_points": ["After Qh5, White's winning chances are 33%."]})
    assert problems("After Qh5, your winning chances are 33%.", facts) == []


@pytest.mark.parametrize("name", ["opera", "century", "rapid_594"])
def test_what_the_human_model_says_always_passes(name):
    game = analyzed(name)
    for ply in range(1, game.plies + 1):
        for chance in (0.36, 0.01):
            model = FakeHumanModel(chance, **{square: 1.0 for square in ("e4", "d5", "g1", "f7") if game.positions[ply - 1].piece_at(chess.parse_square(square))})
            if not (prediction := predict_move(model, game.game, game.positions, ply)):
                continue
            block = human_facts(game, ply, prediction)
            for student_is_white in (True, False):
                facts = Grounding(student_is_white)
                facts.add_facts({"human_model": block})
                assert problems(" ".join(student_view(block["in_words"], student_is_white)), facts) == []


@pytest.mark.parametrize("name", ["opera", "century", "rapid_594"])
def test_the_facts_themselves_always_pass(name):
    game = analyzed(name)
    for ply in range(1, game.plies + 1):
        for student_is_white in (True, False):
            facts = move_sheet(game, ply, student_is_white)
            own = Grounding(student_is_white)
            own.add_facts(facts)
            for point in student_view(facts["key_points"], student_is_white):
                assert problems(point, own) == [], point


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("In the middlegame, 28. or your moves are errors.", ["the broken number “28. or”"]),
        ("That is 28. 3 in all.", ["the broken number “28. 3”"]),
        ("12. Nxe5 was an error, and 12. d4 was better.", []),
        ("Look at move 12. Your knight is in danger.", []),
    ],
)
def test_broken_numbers_are_caught(answer, problem):
    assert [claim for claim in check(answer, grounding()).unverified_claims if "broken" in claim] == problem


def test_counts_for_the_hallucinated_move_rate():
    found = check("After Nd5 comes Nxd5, not Qh5.", grounding())
    assert (found.mentioned, found.unverified_moves) == (3, ["Qh5"])


def test_sentences_keep_move_numbers_together():
    text = "You played 10. Nd5. Then 10... Nxd5 came!\n\n- Look first. It helps"
    parts = sentences(text)
    assert parts == ["You played 10. Nd5. ", "Then 10... Nxd5 came!\n\n", "- Look first. ", "It helps"]
    assert "".join(parts) == text


HISTORY = [
    "You left a piece hanging 14 times, in 9 of your last 50 games.",
    "In the middlegame, 24.8% of your moves are errors, compared with 16% overall.",
]


def grounding_with_history() -> Grounding:
    facts = grounding()
    facts.add_facts({"player_history": HISTORY})
    return facts


@pytest.mark.parametrize(
    "answer",
    [
        "You left a piece hanging 14 times in your last 50 games.",
        "It is a pattern: 14 times in 9 of your last 50 games, a piece was left hanging.",
        "In the middlegame, 24.8% of your moves are errors.",
        "In your last 50 games, 24.8% of your middlegame moves were errors.",
        "Your chances drop to 7%, and you left a piece hanging 14 times in your last 50 games.",
    ],
)
def test_the_history_may_be_cited(answer):
    assert problems(answer, grounding_with_history()) == []


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        ("You left a piece hanging 15 times in your last 50 games.", "15"),
        ("You left a piece hanging 14 times in your last 40 games.", "40"),
        ("You allowed a fork 14 times in your last 50 games.", "14"),
        ("In the endgame, 24.8% of your moves are errors.", "24.8%"),
        ("You played 93% of your moves well.", "93%"),
        # The history is no evidence for the board.
        ("This move allows a fork.", "fork"),
    ],
)
def test_a_wrong_history_is_caught(answer, problem):
    assert problem in problems(answer, grounding_with_history())


def test_nothing_is_known_about_other_games_without_a_history():
    assert problems("You did this in 9 of your last 50 games.") != []
    assert problems("This is a pattern in your recent games.") != []


@pytest.mark.parametrize(
    "answer",
    [
        "My rook takes your knight.",
        "This allows me to take your knight.",
        "Now I simply take the piece.",
        "My best reply is clear.",
        "That leaves your king exposed.",
        "You moved your king into check.",
        "Your king can be captured.",
    ],
)
def test_the_coach_is_no_player_and_kings_are_not_taken(answer):
    assert problems(answer) != []


@pytest.mark.parametrize(
    "answer",
    [
        "My old ship had a leak like this one.",
        "Let me tell you what I would do with such a hull.",
        "When an opponent blunders, take what they leave behind.",
        "Try to avoid such a blunder in the next storm.",
    ],
)
def test_a_character_may_talk_like_one(answer):
    assert problems(answer, grounding("23.Be2")) == []
