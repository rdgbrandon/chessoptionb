"""The coach with a scripted model: what reaches the student, and what does not."""

import asyncio
import json

import pytest
from sqlmodel import Session, select

from app.coach.coach import Coach, Event, Relationship
from app.coach.factsheet import move_sheet
from app.coach.personas import PRESETS_BY_ID
from app.coach.providers.base import Message, Original, Provider, ProviderError, ToolCall, Usage
from app.coach.tools import ToolBox
from app.db import LLMCall, create_database
from app.schemas import ChatTurn
from tests.analyzed import FakeEngines, FakeHumanModel, analyzed, ply_of
from tests.test_player_model import make_model

TRUE = "Your bishop on f4 was in danger. "
ALSO_TRUE = "Instead, dxe5 was better."
INVENTED = "You should have played Qh5. "


class ScriptedModel(Provider):
    """Gives the prepared answers in turn. An answer is a list of parts, or an error to raise."""

    name, model = "scripted", "test"

    def __init__(self, *answers):
        self._answers = list(answers)
        self.requests: list[list[Message]] = []
        self.may_call: list[bool] = []

    async def chat(self, messages, tools=(), may_call=True, schema=None):
        self.requests.append(list(messages))
        self.may_call.append(bool(tools) and may_call)
        answer = self._answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        for part in answer:
            yield part
        yield Usage(100, 10)


@pytest.fixture
def database(tmp_path):
    engine = create_database(tmp_path / "coach.db")
    yield engine
    engine.dispose()


def collect(events) -> list[Event]:
    async def run():
        return [event async for event in events]

    return asyncio.run(run())


def explain(model, database, move="10.Nd5", engines=None, human_model=None) -> list[Event]:
    game = analyzed("rapid_594")
    toolbox = ToolBox(game, engines or FakeEngines(), True)
    return collect(Coach(model, database, human_model).explain(game, ply_of(game, move), toolbox, True))


def ask(model, database, question, *earlier, engines=None, move="10.Nd5", human_model=None) -> list[Event]:
    game = analyzed("rapid_594")
    toolbox = ToolBox(game, engines or FakeEngines(), True)
    turns = [*earlier, ChatTurn(role="user", content=question)]
    return collect(Coach(model, database, human_model).chat(game, ply_of(game, move), turns, toolbox, True))


def shown(events: list[Event]) -> str:
    """What the student sees in the end."""
    text = ""
    for event in events:
        text = "" if event.name == "reset" else text + event.data["text"] if event.name == "text" else text
    return text


def logged(database) -> list[LLMCall]:
    with Session(database) as session:
        return list(session.exec(select(LLMCall)))


def test_verified_sentences_are_streamed_one_by_one(database):
    events = explain(ScriptedModel(["Your bishop on f4 ", "was in danger. Inst", "ead, dxe5 was better."]), database)

    assert events == [Event("text", {"text": TRUE}), Event("text", {"text": ALSO_TRUE}), Event("done")]


def test_an_invented_move_is_never_shown_and_the_model_gets_a_second_try(database):
    model = ScriptedModel([TRUE + INVENTED + ALSO_TRUE], [TRUE + ALSO_TRUE])

    events = explain(model, database)

    assert "Qh5" not in "".join(str(event.data) for event in events)
    assert [event.name for event in events] == ["text", "reset", "text", "text", "done"]
    assert shown(events) == TRUE + ALSO_TRUE
    assert "Qh5" in model.requests[1][-1].content, "the second request names the invented move"


def test_a_sentence_that_fails_twice_is_dropped_and_logged(database):
    events = explain(ScriptedModel([INVENTED + TRUE], [TRUE + INVENTED + ALSO_TRUE]), database)

    assert shown(events) == TRUE + ALSO_TRUE
    first, second = logged(database)
    assert (first.attempt, first.moves_unverified, first.dropped_sentences) == (1, 1, 0)
    assert (second.attempt, json.loads(second.problems), second.dropped_sentences) == (2, ["Qh5"], 1)
    assert 0 < second.hallucinated_move_rate < 1


def test_an_answer_without_one_true_sentence_becomes_an_error(database):
    events = explain(ScriptedModel([INVENTED], [INVENTED]), database)

    assert [event.name for event in events] == ["error"]
    assert "Qh5" not in events[0].data["detail"]


def test_an_explanation_is_kept_for_the_next_time(database):
    explain(ScriptedModel([TRUE]), database)

    assert shown(explain(ScriptedModel(), database)) == TRUE.strip(), "the model is not asked again"


def test_provider_errors_reach_the_student_and_are_not_kept(database):
    events = explain(ScriptedModel(ProviderError("Ollama is not running.")), database)

    assert events == [Event("error", {"detail": "Ollama is not running."})]
    assert shown(explain(ScriptedModel([TRUE]), database)) == TRUE


def test_every_call_is_logged(database):
    explain(ScriptedModel([TRUE]), database)

    [call] = logged(database)
    assert (call.kind, call.prompt_version, call.provider) == ("explain", "EXPLAIN_MOVE_V1", "scripted")
    assert (call.prompt_tokens, call.completion_tokens) == (100, 10)
    assert (call.moves_mentioned, call.hallucinated_move_rate) == (1, 0)


def test_the_prompt_speaks_about_the_student_and_carries_no_raw_pgn(database):
    model = ScriptedModel([TRUE])
    explain(model, database)

    system, question = model.requests[0]
    assert "rated 594" in system.content
    assert "Your bishop on f4 was already in danger" in question.content
    assert "I played Nd5" in question.content
    assert "White's" not in question.content and "1. e4" not in question.content


EYE_CATCHER = "Your opponent's knight on f6 catches the eye of many players."


def test_the_human_model_adds_what_players_of_this_level_do(database):
    model = ScriptedModel([EYE_CATCHER])
    events = explain(model, database, move="11.Nxf6+", human_model=FakeHumanModel(0.36, f6=4.9, d5=1.7))

    question = model.requests[0][-1].content
    assert "About 36% of players at your level would play Nxf6+ here." in question
    assert 'how common this move is among players of that level' in question
    assert "rating_used" not in question and "top_squares" not in question
    assert shown(events) == EYE_CATCHER
    assert logged(database)[0].prompt_version == "EXPLAIN_MOVE_V2"


def test_the_coach_is_asked_for_a_reason_only_if_there_is_one(database):
    for chance, expected in ((0.36, True), (0.01, False)):
        model = ScriptedModel([TRUE], [TRUE])
        explain(model, database, move="11.Nxf6+", human_model=FakeHumanModel(chance, f6=4.9))
        assert ("what catches their eye most" in model.requests[0][-1].content) is expected


def test_without_the_human_model_the_prompt_is_the_old_one_and_the_claim_is_rejected(database):
    true = "You take your opponent's knight on f6."
    model = ScriptedModel([f"{true} {EYE_CATCHER}"], [true])

    assert shown(explain(model, database, move="11.Nxf6+")) == true
    assert "human_model" not in model.requests[0][-1].content
    assert logged(database)[0].prompt_version == "EXPLAIN_MOVE_V1"


def test_explanations_with_and_without_the_human_model_are_kept_apart(database):
    explain(ScriptedModel([TRUE]), database)
    assert shown(explain(ScriptedModel([ALSO_TRUE]), database, human_model=FakeHumanModel())) == ALSO_TRUE


def test_chat_can_tell_what_other_players_do(database):
    model = ScriptedModel(["About 31% of players at your level would play it."])
    events = ask(model, database, "Do others play this too?", human_model=FakeHumanModel())

    assert shown(events) == "About 31% of players at your level would play it."
    assert "About 31% of players at your level would play Nd5 here." in model.requests[0][0].content


def test_an_ordinary_move_comes_without_half_a_comparison(database):
    model = ScriptedModel(["You develop your knight."])
    explain(model, database, move="5.Nf3")

    question = model.requests[0][-1].content
    assert "Your winning chances are" in question
    assert '"best":' not in question


def test_a_move_the_model_was_not_shown_counts_as_invented(database):
    sheet = move_sheet(analyzed("rapid_594"), 9, True)
    unseen = sheet["second_best"]["san"]
    assert not any(unseen in point for point in sheet["key_points"])

    events = explain(ScriptedModel([f"Also good was {unseen}."], ["You develop your knight."]), database, move="5.Nf3")

    assert shown(events) == "You develop your knight."


def test_a_brilliant_move_shows_what_happens_when_the_offer_is_accepted(database):
    game, engines = analyzed("century"), FakeEngines()
    model = ScriptedModel(["Be6 is strong."])

    collect(Coach(model, database).explain(game, ply_of(game, "17...Be6"), ToolBox(game, engines, False), False))

    assert "Bxb6" in model.requests[0][-1].content
    assert len(engines.asked) == 1


def test_the_summary_starts_with_the_key_moments(database):
    game = analyzed("rapid_594")
    events = collect(Coach(ScriptedModel(["10. Nd5 cost you the most."]), database).summarize(game, True))

    assert events[0].name == "moments"
    assert events[0].data[0] == {
        "ply": 19,
        "move_number": 10,
        "side": "white",
        "san": "Nd5",
        "classification": "blunder",
        "best_san": "dxe5",
    }
    assert shown(events) == "10. Nd5 cost you the most."


def test_summaries_for_both_players_are_kept_apart(database):
    game = analyzed("rapid_594")
    model = ScriptedModel(["You lost."], ["You won."])
    for student_is_white, text in ((True, "You lost."), (False, "You won.")):
        assert shown(collect(Coach(model, database).summarize(game, student_is_white))) == text


def test_the_model_can_look_something_up(database):
    call = ToolCall("get_move_facts", {"ply": 25}, id="call-1")
    model = ScriptedModel([call, Original("raw turn")], ["Nxe5 was a mistake."])

    events = ask(model, database, "What else went wrong?")

    assert events[0] == Event("lookup", {"tool": "get_move_facts"})
    assert shown(events) == "Nxe5 was a mistake."
    *_, turn, result = model.requests[1]
    assert (turn.tool_calls, turn.original) == ((call,), "raw turn")
    assert result.result_of == call and "Nxe5" in result.content
    assert logged(database)[0].tool_calls == 1


def test_a_tool_call_written_as_text_is_run_and_not_shown(database):
    model = ScriptedModel(['{"tool": "get_move_', 'facts", "args": {"ply": 25}}'], ["Nxe5 was a mistake."])

    events = ask(model, database, "What else went wrong?")

    assert [event.name for event in events] == ["lookup", "text", "done"]
    assert shown(events) == "Nxe5 was a mistake."


def test_lookups_end_after_three_rounds(database):
    call = ToolCall("get_move_facts", {"ply": 25})
    model = ScriptedModel([call], [call], [call], ["Nxe5 was a mistake."])

    assert shown(ask(model, database, "What else?")) == "Nxe5 was a mistake."
    assert model.may_call == [True, True, True, False]


def test_a_move_in_the_question_is_looked_up_first(database):
    engines, model = FakeEngines(), ScriptedModel(["After Bg5, your winning chances are 50%."])

    events = ask(model, database, "Why not Bg5?", engines=engines)

    assert shown(events) == "After Bg5, your winning chances are 50%."
    assert len(engines.asked) == 1
    assert "After Bg5, your winning chances are 50%." in model.requests[0][-1].content


def test_a_question_about_another_move_of_the_game_gets_its_facts(database):
    engines, model = FakeEngines(), ScriptedModel(["Nxe5 was a mistake."])

    assert shown(ask(model, database, "And why was 13. Nxe5 bad?", engines=engines)) == "Nxe5 was a mistake."
    assert engines.asked == []


def test_chat_knows_the_key_moments_of_the_whole_game(database):
    model = ScriptedModel(["Your worst move was 10. Nd5. It dropped your winning chances from 51% to 7%."])

    events = ask(model, database, "What was my worst move?", move="5.Nf3")

    assert "51% to 7%" in shown(events)
    facts = model.requests[0][0].content
    assert "10. Nd5 in the opening: your winning chances fell from 51% to 7%" in facts
    assert facts.index('"10. Nd5", "played_by"') < facts.index('"10... exd4", "played_by"') < facts.index('"13. Nxe5", "played_by"')


def test_chat_knows_what_is_in_danger_on_the_board(database):
    model = ScriptedModel(["Your bishop on f4 is in danger."])

    ask(model, database, "What is the threat?")

    facts = model.requests[0][0].content
    assert "Your bishop on f4 is in danger: your opponent's pawn on e5 can take it." in facts


def test_an_impossible_move_in_the_question_is_named_as_such(database):
    answer = "Qh8 is not a legal move here."

    assert shown(ask(ScriptedModel([answer]), database, "Why not Qh8?")) == answer


def question_to_model(database, question: str, move: str = "10.Nd5") -> str:
    """What the model is asked, together with the engine's facts about the moves in the question."""
    model = ScriptedModel(["That is a good question."])
    ask(model, database, question, move=move)
    return model.requests[0][-1].content


@pytest.mark.parametrize("question", ["What if I had castled queenside here?", "Was long castling possible?"])
def test_castling_may_be_asked_about_in_words(database, question):
    asked = question_to_model(database, question)
    assert "O-O-O is not a legal move here, because your king has already left e1." in asked
    assert '"O-O is' not in asked, "only the side in question"


def test_castling_of_the_opponent_is_a_different_question(database):
    assert '"moved_by": "opponent of the student"' in question_to_model(database, "Why did my opponent castle?")


def test_a_player_who_has_castled_cannot_castle_again(database):
    asked = question_to_model(database, "Why can't I castle kingside?")
    assert "Your king castles kingside" in asked
    assert "O-O is not a legal move here, because your king has already left e1." in asked


def test_a_question_may_be_wrong_about_what_is_legal(database):
    asked = question_to_model(database, "Why can't I play dxe5?")
    assert "dxe5 is a legal move here." in asked


def test_earlier_turns_are_part_of_the_conversation(database):
    model = ScriptedModel(["Because your bishop was in danger."])
    ask(model, database, "Why?", ChatTurn(role="user", content="Was it bad?"), ChatTurn(role="assistant", content="Yes."))

    assert [message.role for message in model.requests[0]] == ["system", "user", "assistant", "user"]


def test_chat_answers_are_not_kept(database):
    model = ScriptedModel([TRUE], [ALSO_TRUE])
    assert shown(ask(model, database, "Why?")) == TRUE
    assert shown(ask(model, database, "Why?")) == ALSO_TRUE


def run_tool(name: str, args: dict) -> dict:
    return asyncio.run(ToolBox(analyzed("rapid_594"), FakeEngines(), True).run(name, args))


START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def test_analyze_line_plays_the_moves():
    result = run_tool("analyze_line", {"fen": START, "moves_san": ["e4", "e5"]})

    assert result["in_words"] == ["White's pawn on e2 moves to e4", "Black's pawn on e7 moves to e5"]
    assert result["key_points"][0] == "After e4 e5, White's winning chances are 50%."


def test_analyze_position_gives_the_engines_lines():
    result = run_tool("analyze_position", {"fen": START})
    assert result["side_to_move"] == "white"
    assert result["best_lines"][0]["win_pct"] == 50


def test_a_line_may_end_the_game():
    assert run_tool("analyze_line", {"fen": START, "moves_san": "f3 e5 g4 Qh4#"})["game_over"] == "checkmate"


@pytest.mark.parametrize(
    ("name", "args", "error"),
    [
        ("analyze_line", {"fen": START, "moves_san": ["Ke2"]}, "Ke2 is not a legal move here, because White's pawn on e2 is in the way."),
        ("analyze_line", {"fen": START}, "'moves_san' is missing"),
        ("analyze_position", {"fen": "nonsense"}, "fen"),
        ("analyze_position", {"fen": "8/8/8/8/8/8/8/8 w - - 0 1"}, "not a legal position"),
        ("get_move_facts", {"ply": 500}, "plies 1 to 94"),
        ("get_move_facts", {"ply": None}, "int()"),
        ("make_coffee", {}, "no tool named make_coffee"),
    ],
)
def test_bad_tool_calls_explain_themselves(name, args, error):
    assert error in run_tool(name, args)["error"]


KNOWN = Relationship(PRESETS_BY_ID["ilka"], make_model())


def explain_to(relationship, model, database, move="23.Be2") -> list[Event]:
    game = analyzed("rapid_594")
    toolbox = ToolBox(game, FakeEngines(), True)
    return collect(Coach(model, database).explain(game, ply_of(game, move), toolbox, True, relationship))


def test_the_prompt_has_rules_character_student_and_facts_in_this_order(database):
    model = ScriptedModel(["Look first."])
    explain_to(KNOWN, model, database)

    text = "\n".join(message.content for message in model.requests[0])
    order = ["They take priority", "You are Coach Ilka", "In your last 32 games", "FACTS", "player_history", "TASK"]
    places = [text.index(part) for part in order]
    assert places == sorted(places)
    assert "pattern in my games" in text
    assert logged(database)[0].prompt_version.startswith("EXPLAIN_MOVE_V3/ilka:")


def test_a_note_is_written_again_when_the_student_has_changed(database):
    model = ScriptedModel(["Look first."], ["Better."])
    explain_to(KNOWN, model, database)
    assert shown(explain_to(KNOWN, model, database)) == "Look first."

    more = Relationship(KNOWN.persona, make_model(recent=13))
    assert shown(explain_to(more, model, database)) == "Better."


def test_a_coach_who_talks_like_a_player_is_told_so(database):
    model = ScriptedModel(["My rook takes it."], ["Your opponent takes it."])

    assert shown(explain_to(KNOWN, model, database)) == "Your opponent takes it."
    correction = model.requests[1][-1].content
    assert "as if you were a player" in correction
    assert "not in the facts" not in correction


def test_percentages_in_words_are_repaired_instead_of_rejected(database):
    model = ScriptedModel(["This leaves you with a seven percent chance."])

    assert shown(explain(model, database)) == "This leaves you with a 7 percent chance."


def test_every_task_is_in_character(database):
    game = analyzed("rapid_594")
    toolbox = ToolBox(game, FakeEngines(), True)
    model = ScriptedModel(["You lost."], ["Look first."])
    coach = Coach(model, database)
    collect(coach.summarize(game, True, KNOWN))
    collect(coach.chat(game, 19, [ChatTurn(role="user", content="Why?")], toolbox, True, KNOWN))

    for request in model.requests:
        assert "You are Coach Ilka" in request[0].content
        assert "You left a piece hanging 20 times" in request[0].content
