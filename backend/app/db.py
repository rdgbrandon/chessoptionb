"""Tables and database setup: a SQLite file, or Postgres on hosts without a lasting disk."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, make_url
from sqlalchemy.exc import IntegrityError
from sqlmodel import Field, Session, SQLModel, create_engine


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


class GameRecord(SQLModel, table=True):
    """The moves of one player in one game, as judged by the rules: the raw material for the profile."""

    game_id: str = Field(primary_key=True)
    side: str = Field(primary_key=True)
    # Changes with the rules, so that records of older rules are not used any more.
    version: int = Field(primary_key=True)
    moves: str


class PlayerMemory(SQLModel, table=True):
    """What the coach has learned about a player: a `PlayerModel` as JSON. Made again after every batch of games."""

    username: str = Field(primary_key=True)
    # The same as for GameRecord.
    version: int = Field(primary_key=True)
    data: str


class CustomCoach(SQLModel, table=True):
    """A coach that a user has created: a `Persona` as JSON."""

    id: str = Field(primary_key=True)
    data: str


class CoachNote(SQLModel, table=True):
    """A finished explanation, summary (ply 0) or study plan, so that the same question is not asked twice."""

    # The game, or for a study plan the statistics it is based on.
    game_id: str = Field(primary_key=True)
    ply: int = Field(primary_key=True)
    # The student's side: the coach addresses them.
    side: str = Field(primary_key=True)
    # With the coach who wrote it, if that is not the default one.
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


def create_database(path: Path, url: str = "") -> Engine:
    """Open the Postgres database at `url`, or else the SQLite file at `path`, and create missing tables."""
    if url:
        engine = create_engine(
            make_url(url).set(drivername="postgresql+psycopg"),
            pool_pre_ping=True,  # A hosted database closes idle connections.
            connect_args={"prepare_threshold": None},  # Its connection pooler may not keep prepared statements.
        )
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    return engine


def store(session: Session, *rows: SQLModel) -> None:
    """Insert or update, and commit."""
    try:
        _merge(session, rows)
    except IntegrityError:
        # Another server inserted the same row in between. Now it is found and updated.
        session.rollback()
        _merge(session, rows)


def _merge(session: Session, rows: tuple[SQLModel, ...]) -> None:
    for row in rows:
        session.merge(row)
    session.commit()
