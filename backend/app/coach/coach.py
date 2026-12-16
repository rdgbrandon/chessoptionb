"""Turns facts into an answer: runs the model and its tools, and lets only verified sentences through."""

import asyncio
import hashlib
import json
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field

import chess
from sqlalchemy import Engine
from sqlmodel import Session

from app.analysis.classify import Classification
from app.analysis.human_model import HumanModel, predict_move
from app.analysis.key_moments import key_moments
from app.analysis.player_model import PlayerModel
from app.analysis.profile import Profile
from app.analysis.words import why_illegal
from app.coach import prompts
from app.coach.citations import percents_in_digits
from app.coach.factsheet import AnalyzedGame, game_sheet, human_facts, moment, move_sheet, notable_moves
from app.coach.key_points import threats
from app.coach.personas import DEFAULT, Persona, weaknesses_in_focus
from app.coach.player_history import history_of_move, player_summary
from app.coach.providers.base import Message, Original, Provider, ProviderError, ToolCall, Usage
from app.coach.student_view import student_view
from app.coach.study_sheet import student_rating, study_sheet
from app.coach.tools import TOOLS, ToolBox
from app.coach.validator import SQUARE, Check, Grounding, check, move_number, moves_in, normalize, sentences
from app.db import CoachNote, LLMCall, store
from app.schemas import ChatTurn

MAX_TOOL_ROUNDS = 3
# Earlier chat turns sent along with a question.
CHAT_HISTORY = 6
MAX_LOOKUPS = 2
# "castled queenside", "castle", "long castling"
CASTLING = re.compile(
    r"\bcastl\w*(?:\s+(?:on\s+the\s+|to\s+the\s+)?(king|queen|short|long))?|\b(king|queen|short|long)(?:\s?side)?\s+(?=castl)",
    re.IGNORECASE,
)
CASTLING_MOVES = {"king": "O-O", "short": "O-O", "queen": "O-O-O", "long": "O-O-O"}
THE_OPPONENT = re.compile(r"\b(?:opponent|they|them)\b", re.IGNORECASE)
NO_VERIFIED_ANSWER = "The coach could not give an answer that matches the engine's facts. Try again."


@dataclass(frozen=True)
class Event:
    """One server-sent event: `moments`, `text`, `reset`, `lookup`, `done` or `error`."""

    name: str
    data: dict | list = field(default_factory=dict)


@dataclass(frozen=True)
class Relationship:
    """Who talks to whom: the coach's character, and what is known about the student from their other games."""

    persona: Persona = DEFAULT
    student: PlayerModel | None = None

    @property
    def summary(self) -> list[str]:
        return player_summary(self.student) if self.student else []

    @property
    def summary_for_a_move(self) -> list[str]:
        """Without habits: those that fit a move are in its "player_history", and others would be blamed on it."""
        return player_summary(self.student, with_habits=False) if self.student else []


STRANGERS = Relationship()


@dataclass
class Task:
    """One question for the model, with everything that may be said in the answer."""

    kind: str
    prompt_version: str
    messages: list[Message]
    grounding: Grounding
    persona: Persona = DEFAULT
    toolbox: ToolBox | None = None
    # Where to keep the answer, for tasks whose answer does not change.
    note_key: tuple[str, int, str] | None = None
    # What the prompt says about the student's other games. New games change it, and then the answer is out of date.
    about_student: tuple[str, ...] = ()


@dataclass
class _Attempt:
    number: int
    started: float = field(default_factory=time.perf_counter)
    text: str = ""
    result: Check = field(default_factory=Check)
    dropped: int = 0
    tool_calls: int = 0
    usage: Usage = Usage()


class Coach:
    def __init__(self, provider: Provider, database: Engine, human_model: HumanModel | None = None):
        self._provider = provider
        self._database = database
        self._human_model = human_model

    async def explain(
        self,
        game: AnalyzedGame,
        ply: int,
        toolbox: ToolBox,
        student_is_white: bool,
        relationship: Relationship = STRANGERS,
    ) -> AsyncIterator[Event]:
        async for event in self.answer(await self.explain_task(game, ply, toolbox, student_is_white, relationship)):
            yield event

    async def explain_task(
        self,
        game: AnalyzedGame,
        ply: int,
        toolbox: ToolBox,
        student_is_white: bool,
        relationship: Relationship = STRANGERS,
    ) -> Task:
        """The prompt for an explanation. The training pipeline uses it too, so that a model learns from the same text."""
        sheet = await self._sheet(game, ply, student_is_white, relationship)
        persona = relationship.persona
        about_student = relationship.summary_for_a_move
        classification = game.review.moves[ply - 1].classification
        if classification == Classification.BRILLIANT:
            sheet["if_accepted"] = await toolbox.accepted_offers(ply)
        return Task(
            kind="explain",
            prompt_version=prompts.explain_version(sheet),
            messages=[
                Message(
                    "system",
                    prompts.system_prompt(
                        game.rating(student_is_white),
                        persona,
                        about_student,
                        prompts.saying_for(persona, f"{game.game.id} {ply}", prompts.EXPLANATIONS_PER_SAYING),
                    ),
                ),
                Message("user", prompts.explain_move(sheet, classification, student_is_white, persona)),
            ],
            grounding=_grounding(
                game,
                sheet | {"about_the_student": about_student},
                student_is_white,
                prompts.hidden_facts(classification) & (prompts.HIDDEN_MOVES | {"best"}),
            ),
            persona=persona,
            note_key=(game.game.id, ply, _side(student_is_white)),
            about_student=(*about_student, *sheet.get("player_history", [])),
        )

    async def summarize(
        self, game: AnalyzedGame, student_is_white: bool, relationship: Relationship = STRANGERS
    ) -> AsyncIterator[Event]:
        yield Event("moments", [moment(game, move) for move in key_moments(game.review, student_is_white)])
        sheet = game_sheet(game, student_is_white)
        persona = relationship.persona
        task = Task(
            kind="summary",
            prompt_version="GAME_SUMMARY_V1",
            messages=[
                Message(
                    "system",
                    prompts.system_prompt(
                        game.rating(student_is_white),
                        persona,
                        relationship.summary,
                        prompts.saying_for(persona, game.game.id),
                    ),
                ),
                Message("user", prompts.game_summary(sheet, student_is_white, persona)),
            ],
            grounding=_grounding(game, sheet | {"about_the_student": relationship.summary}, student_is_white),
            persona=persona,
            note_key=(game.game.id, 0, _side(student_is_white)),
            about_student=tuple(relationship.summary),
        )
        async for event in self.answer(task):
            yield event

    async def study_plan(self, profile: Profile, relationship: Relationship = STRANGERS) -> AsyncIterator[Event]:
        # The sheet says everything about the student, so the prompt needs no summary of them.
        persona = relationship.persona
        sheet = study_sheet(profile, relationship.student, persona)
        grounding = Grounding()
        grounding.add_facts(sheet)
        # The same statistics give the same plan; a new game changes them.
        task = Task(
            kind="study_plan",
            prompt_version="STUDY_PLAN_V2",
            messages=[
                Message(
                    "system",
                    prompts.system_prompt(
                        student_rating(profile), persona, saying=prompts.saying_for(persona, profile.username)
                    ),
                ),
                Message("user", prompts.study_plan(sheet, persona)),
            ],
            grounding=grounding,
            persona=persona,
            note_key=(_fingerprint(sheet), 0, ""),
        )
        async for event in self.answer(task):
            yield event

    async def chat(
        self,
        game: AnalyzedGame,
        ply: int,
        turns: list[ChatTurn],
        toolbox: ToolBox,
        student_is_white: bool,
        relationship: Relationship = STRANGERS,
    ) -> AsyncIterator[Event]:
        persona = relationship.persona
        current = await self._sheet(game, ply, student_is_white, relationship) if ply else None
        overview = game_sheet(game, student_is_white)
        notable = notable_moves(game, student_is_white)
        board = game.positions[ply]
        position = {"side_to_move": chess.COLOR_NAMES[board.turn], "threats": threats(board)}
        facts = {"game": overview, "notable_moves": notable, "current_move": current, "position_on_the_board": position}
        grounding = _grounding(game, facts | {"about_the_student": relationship.summary}, student_is_white)
        *earlier, question = turns[-CHAT_HISTORY - 1 :]
        lookups = await _lookups(game, ply, question.content, toolbox)
        grounding.add_facts(_without(lookups, prompts.HIDDEN_MOVES))

        rules = prompts.system_prompt(game.rating(student_is_white), persona, relationship.summary)
        task = Task(
            kind="chat",
            prompt_version="COACH_CHAT_V3" if current and "human_model" in current else "COACH_CHAT_V2",
            messages=[
                Message("system", f"{rules}\n\n{prompts.chat_context(facts, student_is_white, persona)}"),
                *(Message(turn.role, turn.content) for turn in earlier),
                Message("user", prompts.chat_question(question.content, lookups, student_is_white)),
            ],
            grounding=grounding,
            persona=persona,
            toolbox=toolbox,
        )
        async for event in self.answer(task):
            yield event

    async def _sheet(
        self, game: AnalyzedGame, ply: int, student_is_white: bool, relationship: Relationship
    ) -> dict:
        """The fact sheet of a move, with what players of that level would do and what the student usually does."""
        sheet = move_sheet(game, ply, student_is_white)
        if self._human_model:
            prediction = await asyncio.to_thread(predict_move, self._human_model, game.game, game.positions, ply)
            if prediction:
                sheet["human_model"] = human_facts(game, ply, prediction)
        if relationship.student and sheet["moved_by"] == "student":
            focus = weaknesses_in_focus(relationship.persona)
            if history := history_of_move(relationship.student, game, ply, focus):
                sheet["player_history"] = history
        return sheet

    async def answer(self, task: Task) -> AsyncIterator[Event]:
        """Verified sentences, or the note that was kept from the last time."""
        if note := self._load_note(task):
            yield Event("text", {"text": note})
            yield Event("done")
            return
        try:
            async for event in self._verified(task):
                yield event
        except ProviderError as error:
            yield Event("error", {"detail": str(error)})

    async def _verified(self, task: Task) -> AsyncIterator[Event]:
        """Stream sentences that pass the check. After a failure, ask once more; then drop what still fails."""
        note = ""
        for number in (1, 2):
            # A second attempt starts over with a note. Replying to the draft makes small models discuss the note.
            *context, question = task.messages
            messages = [*context, Message(question.role, question.content + note)]
            attempt = _Attempt(number)
            shown = ""
            async for part in self._generate(messages, task, attempt):
                if isinstance(part, Event):
                    if shown:
                        yield Event("reset")
                        shown = ""
                    yield part
                    continue
                part = percents_in_digits(part)
                result = check(part, task.grounding, earlier=attempt.text)
                attempt.result.merge(result)
                attempt.text += part
                if not result.passed and number == 2:
                    attempt.dropped += 1
                elif attempt.result.passed or number == 2:
                    shown += part
                    yield Event("text", {"text": part})
            self._log(task, attempt)

            if attempt.result.passed or number == 2:
                if shown.strip():
                    self._save_note(task, shown.strip())
                    yield Event("done")
                else:
                    yield Event("error", {"detail": NO_VERIFIED_ANSWER})
                return
            if shown:
                yield Event("reset")
            problems = attempt.result.unverified_moves + attempt.result.unverified_claims
            note = f"\n\n{prompts.correction(problems)}"

    async def _generate(self, messages: list[Message], task: Task, attempt: _Attempt) -> AsyncIterator[str | Event]:
        """Stream one answer sentence by sentence. Tool calls run in between and extend `messages`."""
        for round_number in range(MAX_TOOL_ROUNDS + 1):
            can_call = task.toolbox is not None and round_number < MAX_TOOL_ROUNDS
            pending, calls, original = "", [], None
            async for part in self._provider.chat(messages, TOOLS if task.toolbox else (), may_call=can_call):
                if isinstance(part, Usage):
                    attempt.usage = Usage(
                        attempt.usage.prompt_tokens + part.prompt_tokens,
                        attempt.usage.completion_tokens + part.completion_tokens,
                    )
                elif isinstance(part, ToolCall):
                    calls.append(part)
                elif isinstance(part, Original):
                    original = part.content
                else:
                    pending += part
                    if _may_be_tool_call(pending):
                        continue
                    *complete, pending = sentences(pending) or [""]
                    for sentence in complete:
                        yield sentence

            if can_call and not calls and (call := _tool_call_in_text(pending)):
                calls, pending = [call], ""
            if not calls or not can_call:
                if pending.strip() and not _may_be_tool_call(pending):
                    yield pending
                return

            messages.append(Message("assistant", "", tool_calls=tuple(calls), original=original))
            for call in calls:
                yield Event("lookup", {"tool": call.name})
                attempt.tool_calls += 1
                result = await task.toolbox.run(call.name, call.args)
                task.grounding.add_facts(_without(result, prompts.HIDDEN_MOVES))
                shown = student_view(result, task.grounding.student_is_white, prompts.HIDDEN_IN_CHAT)
                messages.append(Message("tool", json.dumps(shown, ensure_ascii=False), result_of=call))

    def _log(self, task: Task, attempt: _Attempt) -> None:
        result = attempt.result
        with Session(self._database) as session:
            session.add(
                LLMCall(
                    kind=task.kind,
                    prompt_version=_version(task),
                    provider=self._provider.name,
                    model=self._provider.model,
                    attempt=attempt.number,
                    prompt_tokens=attempt.usage.prompt_tokens,
                    completion_tokens=attempt.usage.completion_tokens,
                    latency_ms=round(1000 * (time.perf_counter() - attempt.started)),
                    tool_calls=attempt.tool_calls,
                    moves_mentioned=result.mentioned,
                    moves_unverified=len(result.unverified_moves),
                    hallucinated_move_rate=len(result.unverified_moves) / result.mentioned if result.mentioned else 0.0,
                    problems=json.dumps(result.unverified_moves + result.unverified_claims),
                    dropped_sentences=attempt.dropped,
                    answer=attempt.text,
                )
            )
            session.commit()

    def _note_id(self, task: Task) -> dict | None:
        if not task.note_key:
            return None
        game_id, ply, side = task.note_key
        memory = f"@{_fingerprint(task.about_student)}" if task.about_student else ""
        return {
            "game_id": game_id,
            "ply": ply,
            "side": side,
            "prompt_version": _version(task) + memory,
            "model": self._provider.model,
        }

    def _load_note(self, task: Task) -> str | None:
        if not (key := self._note_id(task)):
            return None
        with Session(self._database) as session:
            note = session.get(CoachNote, key)
            return note.text if note else None

    def _save_note(self, task: Task, text: str) -> None:
        if key := self._note_id(task):
            with Session(self._database) as session:
                store(session, CoachNote(**key, text=text))


async def _lookups(game: AnalyzedGame, ply: int, question: str, toolbox: ToolBox) -> list[dict]:
    """Facts about the moves that the student asks about, so that a small model need not think of looking them up."""
    asked = {}
    for match in moves_in(question):
        asked.setdefault(match[0], move_number(question, match))
    if castling := [(match[1] or match[2] or "").lower() for match in CASTLING.finditer(question)]:
        for san in [CASTLING_MOVES[wing] for wing in castling if wing] or ["O-O", "O-O-O"]:
            asked.setdefault(san, None)
    student_asks_for = toolbox.student_is_white != bool(THE_OPPONENT.search(question))
    found = []
    for san, number in list(asked.items())[:MAX_LOOKUPS]:
        # Both players can castle in the same position or game, so the question has to say who is meant.
        sides = [student_asks_for] if normalize(san) in ("O-O", "O-O-O") else chess.COLORS
        played = [
            index for index, move in enumerate(game.moves_san, start=1)
            if normalize(move) == normalize(san) and number in (None, (index + 1) // 2) and (index % 2 == 1) in sides
        ]
        if ply in played:
            continue  # The facts about the current move are there already.
        boards = [board for board in game.positions[max(ply - 1, 0) : ply + 1] if board.turn in sides]
        board = next((board for board in boards if _is_legal(board, san)), None)
        if played and (number or not board):
            nearest = min(played, key=lambda index: abs(index - ply))
            found.append(move_sheet(game, nearest, toolbox.student_is_white))
        if played and number:
            continue
        if board:
            legal = f"{san} is a legal move here."  # The question may say otherwise.
            found.append({"fen": board.fen(), "legal": legal, **await toolbox.line(board.copy(), [san])})
        elif boards and not SQUARE.fullmatch(san):
            own = next((board for board in boards if board.turn == toolbox.student_is_white), boards[0])
            found.append({"key_points": [f"{san} is not a legal move here, because {why_illegal(own, san)}."]})
    return found


def _is_legal(board: chess.Board, san: str) -> bool:
    try:
        board.parse_san(san)
    except ValueError:
        return False
    return True


def _grounding(
    game: AnalyzedGame, facts: dict, student_is_white: bool, hidden: frozenset[str] = prompts.HIDDEN_MOVES
) -> Grounding:
    """Everything in the facts may be said, except for the moves in the `hidden` ones."""
    grounding = Grounding(student_is_white)
    grounding.add_game_moves(game.moves_san)
    grounding.add_facts(_without(facts, hidden))
    return grounding


def _without(facts: object, hidden: frozenset[str]) -> object:
    if isinstance(facts, dict):
        return {key: _without(value, hidden) for key, value in facts.items() if key not in hidden}
    if isinstance(facts, list):
        return [_without(value, hidden) for value in facts]
    return facts


def _version(task: Task) -> str:
    """The prompt and the coach's character, so that every coach keeps their own notes."""
    character = task.persona.fingerprint
    return f"{task.prompt_version}/{task.persona.id[:8]}:{character}" if character else task.prompt_version


def _fingerprint(facts: object) -> str:
    return hashlib.sha256(json.dumps(facts).encode()).hexdigest()[:16]


def _side(white: bool) -> str:
    return chess.COLOR_NAMES[white]


def _may_be_tool_call(text: str) -> bool:
    return text.lstrip().startswith(("{", "```"))


def _tool_call_in_text(text: str) -> ToolCall | None:
    """Small models sometimes write {"tool": ..., "args": ...} as their answer instead of calling the tool."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match or not _may_be_tool_call(text):
        return None
    try:
        data = json.loads(match[0])
    except ValueError:
        return None
    name, args = data.get("tool") or data.get("name"), data.get("args") or data.get("arguments") or {}
    return ToolCall(name, args) if isinstance(name, str) and isinstance(args, dict) else None
