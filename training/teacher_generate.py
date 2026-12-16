"""Step 2: a stronger model explains the chosen moves, with the app's prompts and the app's validator.

    python training/teacher_generate.py --model qwen3.5:9b-q4_K_M
    python training/teacher_generate.py --api

Can be stopped at any time: the next run goes on where this one ended.
"""

import argparse
import asyncio
import time

from common import ANSWERS, DATA, EXAMPLES, GAMES, Answer, Example, Games, explain_task, read_jsonl, settings
from sqlmodel import Session, select

from app.coach.coach import Coach
from app.coach.providers import create_provider
from app.coach.providers.ollama import OllamaProvider
from app.db import LLMCall, create_database
from app.engine.stockfish import EnginePool


async def main(arguments: argparse.Namespace) -> None:
    options = settings(engine_pool_size=2)
    provider = (
        create_provider(settings(llm_provider="api"))
        if arguments.api
        else OllamaProvider(options.ollama_url, arguments.model)
    )
    done = {answer.id for answer in read_jsonl(ANSWERS, Answer)}
    waiting = [example for example in read_jsonl(EXAMPLES, Example) if example.task == "explain" and example.id not in done]
    print(f"{provider.model}: {len(waiting)} explanations to write, {len(done)} are there already", flush=True)

    database = create_database(GAMES)
    # The log of the calls. Notes are kept there too, so it is made again for every run.
    calls = DATA / "teacher.db"
    calls.unlink(missing_ok=True)
    log = create_database(calls)
    engines = EnginePool(options, database)
    games, coach = Games(database, engines), Coach(provider, log)
    started = time.monotonic()
    with ANSWERS.open("a", encoding="utf-8", newline="\n") as file:
        for number, example in enumerate(waiting, start=1):
            task = await explain_task(
                coach, games, example.game_id, example.ply, example.student_is_white, example.coach
            )
            text, error = "", ""
            async for event in coach.answer(task):
                if event.name == "text":
                    text += event.data["text"]
                elif event.name == "reset":
                    text = ""
                elif event.name == "error":
                    error = event.data["detail"]
            with Session(log) as session:
                call = session.exec(select(LLMCall).order_by(LLMCall.id.desc())).first()
            if error and not call:
                raise SystemExit(error)  # The model is not there at all.
            answer = Answer(
                id=example.id,
                model=provider.model,
                text=text.strip(),
                attempts=call.attempt,
                dropped_sentences=call.dropped_sentences,
            )
            file.write(answer.model_dump_json() + "\n")
            file.flush()
            if number % 50 == 0:
                print(f"{number} of {len(waiting)} in {time.monotonic() - started:.0f} s", flush=True)
    await engines.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="qwen3.5:9b-q4_K_M", help="the teacher, a model in Ollama")
    parser.add_argument("--api", action="store_true", help="use the hosted model from .env as the teacher")
    asyncio.run(main(parser.parse_args()))
