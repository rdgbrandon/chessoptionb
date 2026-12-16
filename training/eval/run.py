"""Step 6: compare models on the moves of held-out games.

    python training/eval/run.py                             # everything below, then the report
    python training/eval/run.py --systems base tuned        # only local models
    python training/eval/run.py --report                    # only print the report again, also with --systems

Every system explains the same moves. Counted is the first answer, before the
app would reject or repair anything. Answers are kept in training/eval/results,
so a run that was interrupted goes on where it ended.

- base:     the small model as it is
- tuned:    the same model after the fine-tuning
- teacher:  the larger local model that wrote the training data
- api:      the hosted model from .env
- api-pgn:  the hosted model without the fact sheet: it gets the PGN only (the ablation)
"""

import argparse
import asyncio
import json
import os
import random
import re
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, median
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import EXAMPLES, GAMES, ROOT, Example, Games, NoModel, explain_task, read_jsonl, settings  # noqa: E402
from pydantic import BaseModel  # noqa: E402
from quality import contradicts, names_move, tactics_in_facts, tactics_named  # noqa: E402

from app.analysis.classify import ERRORS, Classification  # noqa: E402
from app.coach import prompts  # noqa: E402
from app.coach.citations import percents_in_digits  # noqa: E402
from app.coach.coach import Coach  # noqa: E402
from app.coach.factsheet import AnalyzedGame, move_sheet  # noqa: E402
from app.coach.personas import DEFAULT_ID  # noqa: E402
from app.coach.providers import create_provider  # noqa: E402
from app.coach.providers.base import Message, Provider, ProviderError, Usage  # noqa: E402
from app.coach.providers.ollama import OllamaProvider  # noqa: E402
from app.coach.student_view import student_view  # noqa: E402
from app.coach.validator import MOVE_CUE, SQUARE, Check, check, moves_in, normalize, sentences  # noqa: E402
from app.db import create_database  # noqa: E402
from app.engine.stockfish import EnginePool  # noqa: E402

RESULTS = Path(__file__).parent / "results"
SYSTEMS = ["base", "tuned", "teacher", "api", "api-pgn"]
HOSTED = ("api", "api-pgn")
# Free tiers allow only a few requests per minute.
PAUSE_S = 4.5
RETRIES = 4
# The end of a sentence, or of the judge's JSON.
COMPLETE = re.compile(r"[.!?}`][\"'”’)*]*\s*$")


class Result(BaseModel):
    """One answer and what the rules found in it."""

    id: str
    system: str
    model: str
    classification: str
    text: str
    latency_s: float
    tokens: int
    moves: int
    # Not in the fact sheet.
    unverified_moves: list[str]
    unverified_claims: list[str]
    # Not possible on the board either, in this position or in a line that starts from it.
    impossible_moves: list[str]
    tactics_in_facts: list[str]
    tactics_named: list[str]
    contradiction: str | None
    # For errors: whether it names a move that the engine finds as good as the best one.
    names_good_move: bool | None


class Scores(BaseModel):
    """The judge's marks from 1 to 5 for one answer."""

    explanation: Literal["A", "B", "C", "D", "E"]
    correctness: int
    clarity: int
    usefulness: int


class Verdict(BaseModel):
    scores: list[Scores]


@dataclass
class Case:
    example: Example
    game: AnalyzedGame
    task: object


def provider_of(system: str, arguments: argparse.Namespace) -> Provider:
    if system in HOSTED:
        return create_provider(settings(llm_provider="api"))
    return OllamaProvider(settings().ollama_url, {"base": arguments.base, "tuned": arguments.tuned}.get(system, arguments.teacher))


async def ask(provider: Provider, messages: list[Message], schema: dict | None = None) -> tuple[str, float, int]:
    """The answer, the seconds it took and its length in tokens. Waits and tries again if a hosted model is busy."""
    for attempt in range(1, RETRIES + 1):
        text, tokens, started = "", 0, time.perf_counter()
        try:
            async for part in provider.chat(messages, schema=schema):
                if isinstance(part, str):
                    text += part
                elif isinstance(part, Usage):
                    tokens = part.completion_tokens
            # Hosted models sometimes stop in the middle of a sentence. Local ones do not.
            if attempt == RETRIES or provider.name == "ollama" or COMPLETE.search(text):
                return text.strip(), time.perf_counter() - started, tokens
            print("  The answer was cut off.", flush=True)
            await asyncio.sleep(PAUSE_S)
        except ProviderError as error:
            if attempt == RETRIES or provider.name == "ollama":
                raise
            print(f"  {error} Waiting {20 * attempt} s.", flush=True)
            await asyncio.sleep(20 * attempt)
    raise AssertionError


def impossible_moves(text: str, game: AnalyzedGame, ply: int) -> list[str]:
    """Moves that can be played neither here nor in a line that the answer has started, and were not played in the game."""
    boards = [game.positions[ply - 1], game.positions[ply]]
    played = {normalize(san) for san in game.moves_san}
    wrong = []
    for match in moves_in(text):
        san = match[0]
        if SQUARE.fullmatch(san) and not MOVE_CUE.search(text[: match.start()]):
            continue  # a square, not a pawn move
        for board in reversed(boards):
            try:
                move = board.parse_san(san.rstrip("+#"))
            except ValueError:
                continue
            boards.append(board.copy(stack=False))
            boards[-1].push(move)
            break
        else:
            if normalize(san) not in played:
                wrong.append(san)
    return wrong


def measure(system: str, model: str, case: Case, text: str, latency: float, tokens: int) -> Result:
    example, game, ply = case.example, case.game, case.example.ply
    found, earlier = Check(), ""
    for sentence in map(percents_in_digits, sentences(text)):
        found.merge(check(sentence, case.task.grounding, earlier=earlier))
        earlier += sentence
    before, reviewed = game.positions[ply - 1], game.review.moves[ply - 1]
    sheet = move_sheet(game, ply, example.student_is_white)
    classification = Classification(example.classification)
    good = [before.san(before.parse_uci(uci)) for uci in [reviewed.best.uci, *reviewed.good_moves]]
    best = sheet["best"]["san"] if isinstance(sheet["best"], dict) else None
    last = tactics_named(sentences(text)[-1]) if text else set()
    return Result(
        id=example.id,
        system=system,
        model=model,
        classification=example.classification,
        text=text,
        latency_s=latency,
        tokens=tokens,
        moves=found.mentioned,
        unverified_moves=found.unverified_moves,
        unverified_claims=found.unverified_claims,
        impossible_moves=impossible_moves(text, game, ply),
        tactics_in_facts=sorted(tactics_in_facts(sheet["key_points"])),
        # The last sentence is a principle for other games.
        tactics_named=sorted(tactics_named(text) - (last - tactics_in_facts(sheet["key_points"]))),
        contradiction=contradicts(text, classification, sheet["played"]["san"], best),
        names_good_move=any(names_move(text, san) for san in good) if classification in ERRORS else None,
    )


def pgn_until(game: AnalyzedGame, ply: int) -> str:
    parts = []
    for index, san in enumerate(game.moves_san[:ply]):
        parts.append(f"{index // 2 + 1}. {san}" if index % 2 == 0 else san)
    return " ".join(parts)


def messages_for(system: str, case: Case) -> list[Message]:
    if system != "api-pgn":
        return case.task.messages
    example, game = case.example, case.game
    return [
        Message(role, content)
        for role, content in prompts.explain_from_pgn(
            pgn_until(game, example.ply),
            game.moves_san[example.ply - 1],
            example.student_is_white,
            (example.ply % 2 == 1) == example.student_is_white,
            game.rating(example.student_is_white),
        )
    ]


async def answer_all(system: str, cases: list[Case], arguments: argparse.Namespace) -> None:
    path = RESULTS / f"{system}.jsonl"
    done = {result.id for result in read_jsonl(path, Result)}
    provider = provider_of(system, arguments)
    waiting = [case for case in cases if case.example.id not in done]
    print(f"{system} ({provider.model}): {len(waiting)} answers to write, {len(done)} are there already", flush=True)
    if waiting and system not in HOSTED:
        await ask(provider, [Message("user", "Say hello.")])  # Loading the model is not part of an answer's time.
    with path.open("a", encoding="utf-8", newline="\n") as file:
        for case in waiting:
            text, latency, tokens = await ask(provider, messages_for(system, case))
            file.write(measure(system, provider.model, case, text, latency, tokens).model_dump_json() + "\n")
            file.flush()
            if system in HOSTED:
                await asyncio.sleep(PAUSE_S)


async def judge_all(cases: list[Case], arguments: argparse.Namespace) -> None:
    """The judge sees all answers about a move at once, in random order and without the names of the systems."""
    path = RESULTS / f"judge-{arguments.judge}.jsonl"
    results = load_results()
    judged = {row["id"] for row in map(json.loads, path.read_text(encoding="utf-8").splitlines())} if path.exists() else set()
    provider = provider_of("api" if arguments.judge == "api" else "teacher", arguments)
    with path.open("a", encoding="utf-8", newline="\n") as file:
        for case in cases:
            example, game = case.example, case.game
            answers = {system: rows[example.id].text for system, rows in results.items() if example.id in rows}
            if example.id in judged or len(answers) < 2:
                continue
            systems = list(answers)
            random.Random(example.id).shuffle(systems)
            letters = {chr(ord("A") + index): system for index, system in enumerate(systems)}
            facts = student_view(move_sheet(game, example.ply, example.student_is_white), example.student_is_white)
            request = prompts.judge_explanations(
                facts, {letter: answers[system] for letter, system in letters.items()}, Verdict.model_json_schema()
            )
            text, *_ = await ask(
                provider, [Message(role, content) for role, content in request], Verdict.model_json_schema()
            )
            try:
                verdict = Verdict.model_validate_json(text[text.index("{") : text.rindex("}") + 1])
            except ValueError:
                print(f"  No usable verdict on {example.id}")
                continue
            scores = {
                letters[row.explanation]: row.model_dump(exclude={"explanation"})
                for row in verdict.scores
                if row.explanation in letters
            }
            file.write(json.dumps({"id": example.id, "judge": provider.model, "scores": scores}) + "\n")
            file.flush()
            if arguments.judge == "api":
                await asyncio.sleep(PAUSE_S)


def load_results() -> dict[str, dict[str, Result]]:
    loaded = {system: {row.id: row for row in read_jsonl(RESULTS / f"{system}.jsonl", Result)} for system in SYSTEMS}
    return {system: rows for system, rows in loaded.items() if rows}


def percent(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


def report(systems: Sequence[str] = SYSTEMS) -> str:
    """The comparison as a Markdown table, over the moves that all of these systems have explained."""
    results = {system: rows for system, rows in load_results().items() if system in systems}
    if not results:
        return "There are no results yet."
    common = set.intersection(*(set(rows) for rows in results.values()))
    columns = {system: [rows[key] for key in sorted(common)] for system, rows in results.items()}
    table: list[tuple[str, list[str]]] = [("Model", [rows[0].model for rows in columns.values()])]

    def add(name: str, value) -> None:
        table.append((name, [value(rows) for rows in columns.values()]))

    add("Explanations", lambda rows: str(len(rows)))
    add("Moves named", lambda rows: str(sum(row.moves for row in rows)))
    add(
        "**Hallucinated move rate** (not in the facts)",
        lambda rows: percent(sum(len(row.unverified_moves) for row in rows), sum(row.moves for row in rows)),
    )
    add("Moves that are impossible on the board", lambda rows: str(sum(len(row.impossible_moves) for row in rows)))
    add(
        "Answers that pass the validator at once",
        lambda rows: percent(sum(not row.unverified_moves and not row.unverified_claims for row in rows), len(rows)),
    )
    add(
        "Names a tactic from the facts, if there is one",
        lambda rows: percent(
            sum(bool(set(row.tactics_named) & set(row.tactics_in_facts)) for row in rows if row.tactics_in_facts),
            sum(bool(row.tactics_in_facts) for row in rows),
        ),
    )
    add(
        "Names a tactic that is not in the facts",
        lambda rows: percent(sum(bool(set(row.tactics_named) - set(row.tactics_in_facts)) for row in rows), len(rows)),
    )
    add("Contradicts the move's label", lambda rows: percent(sum(bool(row.contradiction) for row in rows), len(rows)))
    add(
        "Errors: names a move as good as the best one",
        lambda rows: percent(
            sum(row.names_good_move is True for row in rows), sum(row.names_good_move is not None for row in rows)
        ),
    )
    add("Words per answer", lambda rows: f"{mean(len(row.text.split()) for row in rows):.0f}")
    add("Median time per answer", lambda rows: f"{median(row.latency_s for row in rows):.1f} s")

    for path in sorted(RESULTS.glob("judge-*.jsonl")):
        verdicts = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        verdicts = [row for row in verdicts if row["id"] in common and set(columns) <= set(row["scores"])]
        if not verdicts:
            continue
        for mark in ("correctness", "clarity", "usefulness"):
            values = [f"{mean(row['scores'][system][mark] for row in verdicts):.2f}" for system in columns]
            table.append((f"Judge {verdicts[0]['judge']} ({len(verdicts)} moves): {mark}, 1 to 5", values))

    lines = [f"| | {' | '.join(columns)} |", "|---" * (len(columns) + 1) + "|"]
    return "\n".join([*lines, *(f"| {name} | {' | '.join(values)} |" for name, values in table)])


async def main(arguments: argparse.Namespace) -> None:
    if not arguments.report:
        RESULTS.mkdir(parents=True, exist_ok=True)
        database = create_database(GAMES)
        engines = EnginePool(settings(engine_pool_size=2), database)
        games, coach = Games(database, engines), Coach(NoModel(), database)
        examples = [
            example
            for example in read_jsonl(EXAMPLES, Example)
            # Only the default coach: the comparison without a fact sheet has no character either.
            if example.split == "test" and example.task == "explain" and example.coach == DEFAULT_ID
        ]
        # In a fixed random order, so that a smaller run uses a part of the same moves.
        random.Random(1).shuffle(examples)
        cases = []
        for example in examples[: arguments.examples]:
            task = await explain_task(
                coach, games, example.game_id, example.ply, example.student_is_white, example.coach
            )
            cases.append(Case(example, await games.load(example.game_id), task))
        await engines.close()
        for system in arguments.systems:
            try:
                await answer_all(system, cases, arguments)
            except ProviderError as error:
                print(f"{system} is left out: {error}")
        if arguments.judge != "none":
            try:
                await judge_all(cases, arguments)
            except ProviderError as error:
                print(f"The judge stopped: {error}")
    print(report(arguments.systems))


def load_environment() -> None:
    """The OpenAI library reads its address from the environment, not from .env."""
    file = ROOT / ".env"
    for line in file.read_text(encoding="utf-8").splitlines() if file.exists() else ():
        name, _, value = line.partition("=")
        if name.strip() == "OPENAI_BASE_URL" and value.strip():
            os.environ.setdefault("OPENAI_BASE_URL", value.split("#")[0].strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--systems", nargs="*", choices=SYSTEMS, default=SYSTEMS)
    parser.add_argument("--examples", type=int, default=50)
    parser.add_argument("--judge", choices=["api", "teacher", "none"], default="api")
    parser.add_argument("--base", default="qwen3:4b-instruct")
    parser.add_argument("--tuned", default="chess-coach-qwen")
    parser.add_argument("--teacher", default="qwen3.5:9b-q4_K_M")
    parser.add_argument("--report", action="store_true", help="only print the report")
    load_environment()
    asyncio.run(main(parser.parse_args()))
