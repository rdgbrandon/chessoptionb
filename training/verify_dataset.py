"""Step 3: keep only the answers that are worth learning from, and write the files for the training.

    python training/verify_dataset.py

Every answer passed the validator when it was written. Here it has to pass as a
whole and without a dropped sentence, name only tactics that the facts show, fit
the label of its move, and have the form that the prompt asks for.
"""

import argparse
import asyncio
import json
import re
from collections import Counter, defaultdict

from common import ANSWERS, DATA, EXAMPLES, GAMES, Answer, Example, Games, NoModel, explain_task, read_jsonl, settings
from common import write_jsonl
from quality import contradicts, names_move, tactics_in_facts, tactics_named

from app.analysis.classify import ERRORS, Classification
from app.coach.coach import Coach, Task
from app.coach.validator import check, sentences
from app.db import create_database
from app.engine.stockfish import EnginePool

# Models count words badly, so a little more than asked for is fine.
LENGTH_TOLERANCE = 1.3
MIN_WORDS = 15
LAYOUT = re.compile(r"\*\*|^\s*(?:[-*#]|\d+\.\s)|[{}]", re.MULTILINE)


def facts_of(example: Example) -> dict:
    return json.loads(example.messages[-1]["content"].split("FACTS\n", 1)[1].split("\n\nTASK\n", 1)[0])


def problem_with(example: Example, answer: Answer, task: Task) -> str | None:
    """Why this answer is not used, or None."""
    if [message.content for message in task.messages] != [message["content"] for message in example.messages]:
        return "the prompt has changed since"
    if not answer.text:
        return "no answer"
    if answer.dropped_sentences:
        return "a sentence had to be dropped"
    if not check(answer.text, task.grounding).passed:
        return "the validator rejects it"
    facts = facts_of(example)
    if tactics_named(answer.text) - tactics_in_facts(facts["key_points"]) - _general_advice(answer.text):
        return "names a tactic that is not in the facts"
    best = facts["best"]["san"] if isinstance(facts.get("best"), dict) else None
    classification = Classification(example.classification)
    if contradicts(answer.text, classification, facts["played"]["san"], best):
        return "contradicts the label of the move"
    if classification in ERRORS and best and not names_move(answer.text, best):
        return "does not name the better move"
    words = len(answer.text.split())
    limit = int(re.search(r"under (\d+) words", example.messages[-1]["content"])[1])
    if not MIN_WORDS <= words <= LENGTH_TOLERANCE * limit:
        return "too long or too short"
    if LAYOUT.search(answer.text) or "\n" in answer.text.strip():
        return "wrong layout"
    return None


def _general_advice(text: str) -> set[str]:
    """Tactics in the last sentence, which is a principle for other games."""
    return tactics_named(sentences(text)[-1])


async def main() -> None:
    examples = list(read_jsonl(EXAMPLES, Example))
    answers = {answer.id: answer for answer in read_jsonl(ANSWERS, Answer)}
    database = create_database(GAMES)
    engines = EnginePool(settings(engine_pool_size=2), database)
    games, coach = Games(database, engines), Coach(NoModel(), database)
    kept, reasons = defaultdict(list), Counter()
    for example in examples:
        if example.task == "explain":
            if not (answer := answers.get(example.id)):
                reasons["not written yet"] += 1
                continue
            task = await explain_task(
                coach, games, example.game_id, example.ply, example.student_is_white, example.coach
            )
            if reason := problem_with(example, answer, task):
                reasons[reason] += 1
                continue
            example.answer = answer.text
        kept[example.split].append(example)
    await engines.close()

    for split, rows in kept.items():
        write_jsonl(
            DATA / f"{split}.jsonl",
            (
                {
                    "id": row.id,
                    "task": row.task,
                    "prompt_version": row.prompt_version,
                    "messages": [*row.messages, {"role": "assistant", "content": row.answer}],
                }
                for row in rows
            ),
        )
        print(f"{split}: {len(rows)} examples, {dict(Counter(row.task for row in rows))}")
    print(f"Left out: {dict(reasons.most_common())}")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    asyncio.run(main())
