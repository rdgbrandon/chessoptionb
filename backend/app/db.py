"""SQLite tables and engine setup."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine
from sqlmodel import Field, SQLModel, create_engine


class CachedResponse(SQLModel, table=True):
    """A Chess.com API response, kept so that it can be revalidated by ETag."""

    url: str = Field(primary_key=True)
    body: str
    etag: str | None = None
    fetched_at: float


class Game(SQLModel, table=True):
    """A standard chess game with at least one move, as imported from Chess.com."""

    id: str = Field(primary_key=True)
    url: str
    pgn: str
    white_name: str
    white_rating: int
    white_result: str
    black_name: str
    black_rating: int
    black_result: str
    time_class: str
    time_control: str
    end_time: int
    opening: str | None = None


class EngineResult(SQLModel, table=True):
    """Stockfish's lines for one position, as JSON. Positions are never analyzed twice."""

    fen: str = Field(primary_key=True)
    depth: int = Field(primary_key=True)
    multipv: int = Field(primary_key=True)
    lines: str


class CoachNote(SQLModel, table=True):
    """A finished explanation or summary (ply 0), so that the same question is not asked twice."""

    game_id: str = Field(primary_key=True)
    ply: int = Field(primary_key=True)
    # The student's side: the coach addresses them.
    side: str = Field(primary_key=True)
    prompt_version: str = Field(primary_key=True)
    model: str = Field(primary_key=True)
    text: str


class LLMCall(SQLModel, table=True):
    """One answer of the language model and what the validator found in it."""

    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    kind: str
    prompt_version: str
    provider: str
    model: str
    # 2 when the first answer failed the check.
    attempt: int
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    tool_calls: int
    # Moves and squares in the answer, and how many of them the facts do not contain.
    moves_mentioned: int
    moves_unverified: int
    hallucinated_move_rate: float
    # JSON list of everything that could not be verified.
    problems: str
    dropped_sentences: int
    answer: str


def create_database(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    return engine
