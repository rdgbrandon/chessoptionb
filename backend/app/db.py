"""SQLite tables and engine setup."""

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


def create_database(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    return engine
