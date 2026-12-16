"""The steps of the training pipeline that decide what a model learns, and how the models are compared."""

import asyncio
import importlib.util
import io
import random
import sys
from collections import Counter
from pathlib import Path

import chess.pgn
import pytest

from app.analysis.classify import Classification
from app.coach import prompts
from app.coach.coach import Coach, Relationship
from app.coach.personas import PRESETS_BY_ID
from app.coach.tools import ToolBox
from tests.analyzed import FakeEngines, analyzed, ply_of

TRAINING = Path(__file__).resolve().parents[2] / "training"
if not TRAINING.exists():
    pytest.skip("The Docker image has no training code.", allow_module_level=True)
sys.path.insert(0, str(TRAINING))

import build_dataset  # noqa: E402
import quality  # noqa: E402
import verify_dataset  # noqa: E402
from common import Answer, Example, NoModel  # noqa: E402

spec = importlib.util.spec_from_file_location("eval_run", TRAINING / "eval" / "run.py")
eval_run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval_run)

LICHESS = """[Event "Rated Blitz game"]
[Site "https://lichess.org/abcd1234"]
[White "Somebody"]
[Black "SomebodyElse"]
[Result "{result}"]
[WhiteElo "{white}"]
[BlackElo "1250"]
[Opening "Italian Game"]
[TimeControl "300+0"]
[Termination "{termination}"]

{moves} {result}
"""
KNIGHTS = " ".join(f"{n}. {'Nf3 Nf6' if n % 2 else 'Ng1 Ng8'}" for n in range(1, 25))

GOOD = (
    "You probably wanted to attack the pawn. But your bishop on f4 was already in danger, because your opponent's pawn on "
    "e5 can take it. Instead, dxe5 was better. Always look at what is attacked before you move."
)


def lichess(white="1200", termination="Normal", result="1-0", moves=KNIGHTS) -> chess.pgn.Game:
    text = LICHESS.format(white=white, termination=termination, result=result, moves=moves)
    return chess.pgn.read_game(io.StringIO(text))


def example(move: str = "10.Nd5", persona: str = "maren", task: str = "explain") -> tuple[Example, object]:
    game = analyzed("rapid_594")
    ply = ply_of(game, move)
    coach = Coach(NoModel(), None)
    toolbox = ToolBox(game, FakeEngines(), True)
    prompt = asyncio.run(coach.explain_task(game, ply, toolbox, True, Relationship(PRESETS_BY_ID[persona])))
    row = Example(
        id="x",
        split="train",
        task=task,
        game_id="rapid_594",
        ply=ply,
        student_is_white=True,
        coach=persona,
        classification=game.review.moves[ply - 1].classification,
        prompt_version=prompt.prompt_version,
        messages=[{"role": message.role, "content": message.content} for message in prompt.messages],
    )
    return row, prompt


def problem(text: str, dropped: int = 0, row: Example | None = None) -> str | None:
    standard, prompt = example()
    return verify_dataset.problem_with(
        row or standard, Answer(id="x", model="m", text=text, attempts=1, dropped_sentences=dropped), prompt
    )


def test_games_are_stored_without_names():
    game = build_dataset.to_game(lichess())
    assert (game.id, game.white_rating, game.white_result, game.black_result) == ("lichess-abcd1234", 1200, "win", "resigned")
    assert "Somebody" not in game.model_dump_json()


@pytest.mark.parametrize(
    "unusable",
    [{"white": "?"}, {"white": "2500"}, {"termination": "Rules infraction"}, {"moves": "1. e4 e5"}],
)
def test_some_games_teach_little(unusable):
    assert build_dataset.to_game(lichess(**unusable)) is None


def test_games_are_spread_over_the_ratings():
    games = [lichess("900") for _ in range(20)] + [lichess("1600") for _ in range(3)]
    found = Counter(game.white_rating for game in build_dataset.collect(games, 14))
    assert found == {900: 2, 1600: 2}


def test_errors_and_strong_moves_are_chosen_more_often():
    moves = {label: [(f"game {number}", 10 + index) for number in range(400)] for index, label in enumerate(Classification)}
    chosen = build_dataset.choose(moves, 200, random.Random(1))
    labels = Counter(list(Classification)[ply - 10] for _, ply in chosen)
    assert len(chosen) == 200
    assert labels[Classification.BLUNDER] == 32 and labels[Classification.BOOK] == 8
    assert Classification.FORCED not in labels
    assert build_dataset.choose(moves, 200, random.Random(1)) == chosen, "the same seed gives the same dataset"


def test_no_game_fills_the_dataset_alone():
    moves = {Classification.BLUNDER: [("one", ply) for ply in range(50)]}
    assert len(build_dataset.choose(moves, 1000, random.Random(1))) == build_dataset.MAX_PER_GAME


def test_whole_games_are_held_out():
    splits = Counter(build_dataset.split_of(f"game {number}") for number in range(5000))
    assert splits["test"] == pytest.approx(400, abs=80) and splits["val"] == pytest.approx(200, abs=60)
    assert build_dataset.split_of("game 1") == build_dataset.split_of("game 1")


def test_the_intent_comes_from_what_the_move_does():
    game = analyzed("rapid_594")
    row = build_dataset.intent_example(game, ply_of(game, "10.Nd5"), True)
    assert row.answer.startswith("Control the center: Nd5 places your knight in the center.") or ": Nd5 " in row.answer
    assert row.messages[0]["content"].endswith(prompts.INTENT_LABEL_V1)
    assert build_dataset.intent_of(["develops White's knight", "attacks Black's queen on d8"])[0] == "attack"
    assert build_dataset.intent_of([]) is None


def test_a_good_answer_is_used():
    assert problem(GOOD) is None


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "no answer"),
        (GOOD.replace("dxe5", "Qh5"), "the validator rejects it"),
        (GOOD.replace("Instead, dxe5 was better. ", "It was a fine day for it. "), "does not name the better move"),
        (GOOD.replace("You probably wanted to attack the pawn.", "This was a great move."), "contradicts the label of the move"),
        (f"**Intent** {GOOD}", "wrong layout"),
        ("Instead, dxe5 was better. Look first.", "too long or too short"),
    ],
)
def test_a_bad_answer_is_not_used(text, reason):
    assert problem(text) == reason


def test_an_answer_that_was_repaired_is_not_used():
    assert problem(GOOD, dropped=1) == "a sentence had to be dropped"


def test_an_answer_to_an_older_prompt_is_not_used():
    row, _ = example()
    row.messages[0]["content"] += " "
    assert problem(GOOD, row=row) == "the prompt has changed since"


@pytest.mark.parametrize(
    ("text", "label", "contradicts"),
    [
        ("This was a great move. X.", Classification.BLUNDER, True),
        ("It looks like a good move, but it loses a knight. X.", Classification.BLUNDER, False),
        ("d6 was the best move here. X.", Classification.MISTAKE, False),
        ("With best play, you lose a pawn. X.", Classification.MISTAKE, False),
        ("This move is a mistake. X.", Classification.BEST, True),
        ("This move is no mistake. X.", Classification.BEST, False),
        ("Nc6 is solid. Avoid every blunder.", Classification.BEST, False),
        ("Taking with your b-pawn was an error. X.", Classification.BEST, True),
    ],
)
def test_praise_and_blame_have_to_fit_the_label(text, label, contradicts):
    assert bool(quality.contradicts(text, label, "Nc6", "d6")) == contradicts


@pytest.mark.parametrize(
    ("text", "san", "named"),
    [
        ("Nc5 was better.", "Nc5+", True),
        ("Moving your knight to c5 was better.", "Nc5", True),
        ("Your knight on f6 takes your opponent's pawn on e4.", "Nxe4", True),
        ("Your pawn on c7 could have moved to c6.", "c6", True),
        ("You should have castled.", "O-O", True),
        ("Your knight is on c5.", "Nc5", False),
        ("Your knight waits, and your bishop goes to c5.", "Nc5", False),
        ("Nbd7 was better.", "Nd7", False),
        ("Always develop your pieces.", "Nc5", False),
    ],
)
def test_a_move_can_be_named_in_words(text, san, named):
    assert quality.names_move(text, san) == named


def test_tactics_are_recognized_in_facts_and_answers():
    assert quality.tactics_in_facts(["Your pawn on f2 is pinned to the king.", "Their pawn can take it: in danger."]) == {
        "pin",
        "hanging piece",
    }
    assert quality.tactics_named("This forks both rooks. Nothing is pinned.") == {"fork"}
    # A trade leaves nothing hanging.
    assert quality.tactics_named("Their rook can take back on f1. Your pawn can take it back.") == set()
    assert quality.tactics_named("Their rook can take it.") == {"hanging piece"}


def test_impossible_moves_are_found_on_the_board():
    game = analyzed("rapid_594")
    ply = ply_of(game, "10.Nd5")
    assert eval_run.impossible_moves("After Nd5, exf4 wins a piece, and dxe5 was better.", game, ply) == []
    assert eval_run.impossible_moves("Qh8 was better than Nd5.", game, ply) == ["Qh8"]


def test_an_answer_is_measured_before_it_is_repaired():
    row, prompt = example()
    case = eval_run.Case(row, analyzed("rapid_594"), prompt)
    result = eval_run.measure("base", "m", case, GOOD.replace("Instead", "Not Qh8. Instead"), 1.5, 80)
    assert (result.unverified_moves, result.impossible_moves, result.names_good_move) == (["Qh8"], ["Qh8"], True)
    assert result.tactics_named == result.tactics_in_facts == ["hanging piece"]
    assert result.contradiction is None


class Interrupted(NoModel):
    """Stops in the middle of its first sentence, like a hosted model with a hiccup."""

    name = "openai"

    def __init__(self):
        self.answers = ["This is a mistake because", "This is a mistake."]

    async def chat(self, messages, tools=(), may_call=True, schema=None):
        yield self.answers.pop(0)


def test_a_cut_off_answer_is_asked_for_again(monkeypatch):
    monkeypatch.setattr(eval_run, "PAUSE_S", 0)
    text, *_ = asyncio.run(eval_run.ask(Interrupted(), []))
    assert text == "This is a mistake."


def test_the_comparison_without_facts_gets_only_the_moves():
    row, prompt = example()
    case = eval_run.Case(row, analyzed("rapid_594"), prompt)
    system, task = eval_run.messages_for("api-pgn", case)
    assert "10. Nd5\n\nI just played Nd5." in task.content
    assert "FACTS" not in task.content and "Blunder" not in task.content and "594" in system.content
    assert eval_run.messages_for("tuned", case) == prompt.messages


def test_the_report_compares_the_same_moves_only(tmp_path, monkeypatch):
    monkeypatch.setattr(eval_run, "RESULTS", tmp_path)
    assert eval_run.report() == "There are no results yet."
    row, prompt = example()
    case = eval_run.Case(row, analyzed("rapid_594"), prompt)
    first = eval_run.measure("base", "small", case, GOOD.replace("Instead", "Not Qh8. Instead"), 1.5, 80)
    better = eval_run.measure("tuned", "new", case, GOOD, 1.0, 80)
    only_once = first.model_copy(update={"id": "another move"})
    (tmp_path / "base.jsonl").write_text(f"{first.model_dump_json()}\n{only_once.model_dump_json()}\n", encoding="utf-8")
    (tmp_path / "tuned.jsonl").write_text(better.model_dump_json() + "\n", encoding="utf-8")
    report = eval_run.report()
    assert "| | base | tuned |" in report and "| Explanations | 1 | 1 |" in report
    assert "| Answers that pass the validator at once | 0.0% | 100.0% |" in report
