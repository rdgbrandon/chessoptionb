"""FastAPI entry point. Every route lives under /api so the frontend can proxy one prefix."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated

import chess
import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlmodel import Session

from app.analysis.human_model import HumanModel, load_human_model, predict_move
from app.analysis.openings import book_positions
from app.analysis.review import game_positions, review_game
from app.chesscom.client import ChessComClient, ChessComError, user_agent
from app.chesscom.games import recent_games
from app.coach.coach import Coach, Event
from app.coach.factsheet import AnalyzedGame
from app.coach.providers import create_provider
from app.coach.providers.base import Provider
from app.coach.tools import ToolBox
from app.config import Settings, get_settings
from app.db import Game, create_database, store
from app.engine.stockfish import EnginePool, EngineUnavailable
from app.schemas import ChatRequest, Features, GameDetail, GameListItem, HumanMove, PlayerSummary, StudentSide

TIME_CLASSES = ("rapid", "blitz", "bullet", "daily")

api = APIRouter(prefix="/api")


def get_client(request: Request) -> ChessComClient:
    return request.app.state.chesscom


def get_engines(request: Request) -> EnginePool:
    return request.app.state.engines


def get_coach(request: Request) -> Coach:
    return request.app.state.coach


def get_human_model(request: Request) -> HumanModel | None:
    return request.app.state.human_model


def get_session(request: Request):
    with Session(request.app.state.database) as session:
        yield session


Client = Annotated[ChessComClient, Depends(get_client)]
Engines = Annotated[EnginePool, Depends(get_engines)]
TheCoach = Annotated[Coach, Depends(get_coach)]
Humans = Annotated[HumanModel | None, Depends(get_human_model)]
Database = Annotated[Session, Depends(get_session)]


@api.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@api.get("/features")
async def features(human_model: Humans) -> Features:
    return Features(human_model=human_model is not None)


@api.get("/players/{username}")
async def player(username: str, client: Client) -> PlayerSummary:
    profile = await client.profile(username)
    stats = await client.stats(username)
    ratings = {
        time_class: stats[f"chess_{time_class}"]["last"]["rating"]
        for time_class in TIME_CLASSES
        if "last" in stats.get(f"chess_{time_class}", {})
    }
    return PlayerSummary(username=profile["username"], avatar=profile.get("avatar"), ratings=ratings)


@api.get("/players/{username}/games")
async def player_games(
    username: str, client: Client, session: Database, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[GameListItem]:
    games = await recent_games(client, username, limit)
    items = [GameListItem.for_player(game, username) for game in games]
    store(session, *games)
    return items


def get_game(game_id: str, session: Database) -> Game:
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "This game has not been imported yet. Open it from the player's game list.")
    return game


ImportedGame = Annotated[Game, Depends(get_game)]


@api.get("/games/{game_id}")
async def game_detail(game: ImportedGame) -> GameDetail:
    return GameDetail.model_validate(game, from_attributes=True)


@api.post("/games/{game_id}/analyze")
async def analyze(game: ImportedGame, engines: Engines) -> StreamingResponse:
    """Server-sent events: `progress` after each position, then one `review` or `error`."""
    return event_stream(analysis_events(game.pgn, engines))


async def analysis_events(pgn: str, engines: EnginePool) -> AsyncIterator[str]:
    positions = game_positions(pgn)
    total = len(positions) - 1
    yield server_event("progress", {"done": 0, "total": total})

    lines = [[] for _ in positions]
    try:
        done = -1  # The start position is analyzed too, but it is not a move.
        async for index, result in engines.analyse_game(positions):
            lines[index] = result
            done += 1
            yield server_event("progress", {"done": done, "total": total})
    except EngineUnavailable as error:
        yield server_event("error", {"detail": str(error)})
        return

    # Reading the opening book takes over a second the first time; keep the server responsive.
    await asyncio.to_thread(book_positions)
    yield server_event("review", review_game(positions, lines).model_dump(mode="json"))


@api.get("/games/{game_id}/moves/{ply}/human")
async def human_move(game: ImportedGame, ply: int, human_model: Humans) -> HumanMove:
    """What players of this level would play instead, and which pieces speak for the played move."""
    if not human_model:
        raise HTTPException(404, "The human model is off. Set MAIA_ENABLED=true in .env and restart the app.")
    positions = game_positions(game.pgn)
    if not 1 <= ply < len(positions):
        raise HTTPException(404, "This game has no such move.")
    prediction = await asyncio.to_thread(predict_move, human_model, game, positions, ply)
    if not prediction:
        raise HTTPException(404, "This was the only legal move, so there is nothing to predict.")
    before = positions[ply - 1]
    rating = game.white_rating if before.turn == chess.WHITE else game.black_rating
    return HumanMove.of(prediction, before, rating)


@api.post("/games/{game_id}/moves/{ply}/explain")
async def explain_move(
    game: ImportedGame, ply: int, student: StudentSide, engines: Engines, coach: TheCoach
) -> StreamingResponse:
    """Server-sent events, see `coach_events`."""
    if not 1 <= ply < len(game_positions(game.pgn)):
        raise HTTPException(404, "This game has no such move.")

    def answer(analyzed: AnalyzedGame) -> AsyncIterator[Event]:
        return coach.explain(analyzed, ply, ToolBox(analyzed, engines, student.is_white), student.is_white)

    return event_stream(coach_events(game, engines, answer))


@api.post("/games/{game_id}/summary")
async def summarize_game(
    game: ImportedGame, student: StudentSide, engines: Engines, coach: TheCoach
) -> StreamingResponse:
    """Server-sent events: `moments` with the key moments, then as in `coach_events`."""
    return event_stream(coach_events(game, engines, lambda analyzed: coach.summarize(analyzed, student.is_white)))


@api.post("/games/{game_id}/chat")
async def chat(game: ImportedGame, question: ChatRequest, engines: Engines, coach: TheCoach) -> StreamingResponse:
    """Server-sent events, see `coach_events`."""
    if question.turns[-1].role != "user":
        raise HTTPException(422, "The last turn must be a question.")
    if question.ply >= len(game_positions(game.pgn)):
        raise HTTPException(404, "This game has no such move.")

    def answer(analyzed: AnalyzedGame) -> AsyncIterator[Event]:
        toolbox = ToolBox(analyzed, engines, question.is_white)
        return coach.chat(analyzed, question.ply, question.turns, toolbox, question.is_white)

    return event_stream(coach_events(game, engines, answer))


async def coach_events(
    game: Game, engines: EnginePool, answer: Callable[[AnalyzedGame], AsyncIterator[Event]]
) -> AsyncIterator[str]:
    """`text` adds a verified sentence, `reset` discards the text so far, `lookup` names an engine tool in use.

    Ends with `done` or `error`.
    """
    positions = game_positions(game.pgn)
    lines = [[] for _ in positions]
    try:
        # Answered from the cache: the review page has analyzed the game already.
        async for index, result in engines.analyse_game(positions):
            lines[index] = result
        await asyncio.to_thread(book_positions)
        async for event in answer(AnalyzedGame.build(game, positions, lines)):
            yield server_event(event.name, event.data)
    except EngineUnavailable as error:
        yield server_event("error", {"detail": str(error)})


def event_stream(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(events, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def server_event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


async def chesscom_error(_: Request, error: ChessComError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=error.status_code)


def create_app(
    settings: Settings,
    transport: httpx.AsyncBaseTransport | None = None,
    provider: Provider | None = None,
    human_model: HumanModel | None = None,
) -> FastAPI:
    """Build the app. Tests pass stand-ins for Chess.com, the language model and the human model."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.database = create_database(settings.database_file, settings.database_url)
        async with httpx.AsyncClient(
            headers={"User-Agent": user_agent(settings.chesscom_user_agent)},
            timeout=15,
            follow_redirects=True,
            transport=transport,
        ) as http:
            app.state.chesscom = ChessComClient(http, app.state.database)
            app.state.engines = EnginePool(settings, app.state.database)
            # Loading PyTorch takes seconds.
            app.state.human_model = human_model or await asyncio.to_thread(load_human_model, settings)
            app.state.coach = Coach(
                provider or create_provider(settings), app.state.database, app.state.human_model
            )
            yield
            await app.state.engines.close()
        app.state.database.dispose()

    app = FastAPI(title="Chess Coach API", version="0.4.0", lifespan=lifespan)
    app.include_router(api)
    app.add_exception_handler(ChessComError, chesscom_error)
    return app


app = create_app(get_settings())
