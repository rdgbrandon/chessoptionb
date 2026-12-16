"""What the steps of the training pipeline share.

They build every prompt with the app's own code. So the model is trained on
exactly the text that the app will send it.
"""

import json
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Literal, TypeVar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pydantic import BaseModel  # noqa: E402
from sqlalchemy import Engine  # noqa: E402
from sqlmodel import Session  # noqa: E402

from app.analysis.review import game_positions  # noqa: E402
from app.coach.coach import Coach, Relationship, Task  # noqa: E402
from app.coach.factsheet import AnalyzedGame  # noqa: E402
from app.coach.personas import PRESETS_BY_ID  # noqa: E402
from app.coach.providers.base import Provider  # noqa: E402
from app.coach.tools import ToolBox  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.db import Game  # noqa: E402
from app.engine.stockfish import EnginePool  # noqa: E402

DATA = ROOT / "training" / "data"
# Checkpoints, the adapter and the merged model.
OUTPUT = ROOT / "training" / "output"
# Games and engine results, in the same tables as in the app.
GAMES = DATA / "games.db"
EXAMPLES = DATA / "examples.jsonl"
ANSWERS = DATA / "answers.jsonl"

Split = Literal["train", "val", "test"]
Row = TypeVar("Row", bound=BaseModel)


class Example(BaseModel):
    """One prompt. An `explain` example gets its answer from the teacher, an `intent` example has it already."""

    id: str
    split: Split
    task: Literal["explain", "intent"]
    game_id: str
    ply: int
    student_is_white: bool
    coach: str
    classification: str
    prompt_version: str
    messages: list[dict[str, str]]
    answer: str | None = None


class Answer(BaseModel):
    """What a model wrote for an example, after the validator."""

    id: str
    model: str
    text: str
    # 2 if the first one was rejected.
    attempts: int
    dropped_sentences: int


def settings(**changes: object) -> Settings:
    return get_settings().model_copy(update=changes)


def read_jsonl(path: Path, kind: type[Row]) -> Iterator[Row]:
    if path.exists():
        with path.open(encoding="utf-8") as lines:
            yield from (kind.model_validate_json(line) for line in lines)


def write_jsonl(path: Path, rows: Iterable[BaseModel | dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write((row.model_dump_json() if isinstance(row, BaseModel) else json.dumps(row, ensure_ascii=False)) + "\n")


class Games:
    """The analyzed games. Positions that are not in the database yet are analyzed."""

    def __init__(self, database: Engine, engines: EnginePool):
        self._database = database
        self.engines = engines
        self._last: AnalyzedGame | None = None

    async def load(self, game_id: str) -> AnalyzedGame:
        # Examples of one game come one after another.
        if self._last and self._last.game.id == game_id:
            return self._last
        with Session(self._database) as session:
            game = session.get(Game, game_id)
        positions = game_positions(game.pgn)
        lines = [[] for _ in positions]
        async for index, found in self.engines.analyse_game(positions):
            lines[index] = found
        self._last = AnalyzedGame.build(game, positions, lines)
        return self._last


async def explain_task(coach: Coach, games: Games, game_id: str, ply: int, student_is_white: bool, persona: str) -> Task:
    """The prompt for one move, and everything that may be said in the answer."""
    game = await games.load(game_id)
    toolbox = ToolBox(game, games.engines, student_is_white)
    return await coach.explain_task(game, ply, toolbox, student_is_white, Relationship(PRESETS_BY_ID[persona]))


class NoModel(Provider):
    """For steps that only build prompts."""

    name = model = "none"

    def chat(self, *_: object, **__: object) -> object:
        raise NotImplementedError
