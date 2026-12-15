"""FastAPI entry point. Every route lives under /api so the frontend can proxy one prefix."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlmodel import Session

from app.analysis.openings import book_positions
from app.analysis.review import game_positions, review_game
from app.chesscom.client import ChessComClient, ChessComError, user_agent
from app.chesscom.games import recent_games
from app.config import Settings, get_settings
from app.db import Game, create_database
from app.engine.stockfish import EnginePool, EngineUnavailable
from app.schemas import GameDetail, GameListItem, PlayerSummary

TIME_CLASSES = ("rapid", "blitz", "bullet", "daily")

api = APIRouter(prefix="/api")


def get_client(request: Request) -> ChessComClient:
    return request.app.state.chesscom


def get_engines(request: Request) -> EnginePool:
    return request.app.state.engines


def get_session(request: Request):
    with Session(request.app.state.database) as session:
        yield session


Client = Annotated[ChessComClient, Depends(get_client)]
Engines = Annotated[EnginePool, Depends(get_engines)]
Database = Annotated[Session, Depends(get_session)]


@api.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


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
    for game in games:
        session.merge(game)
    session.commit()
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
    return StreamingResponse(
        analysis_events(game.pgn, engines),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache"},
    )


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


def server_event(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


async def chesscom_error(_: Request, error: ChessComError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=error.status_code)


def create_app(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """Build the app. Tests pass a transport that stands in for Chess.com."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.database = create_database(settings.database_file)
        async with httpx.AsyncClient(
            headers={"User-Agent": user_agent(settings.chesscom_user_agent)},
            timeout=15,
            follow_redirects=True,
            transport=transport,
        ) as http:
            app.state.chesscom = ChessComClient(http, app.state.database)
            app.state.engines = EnginePool(settings, app.state.database)
            yield
            await app.state.engines.close()
        app.state.database.dispose()

    app = FastAPI(title="Chess Coach API", version="0.3.0", lifespan=lifespan)
    app.include_router(api)
    app.add_exception_handler(ChessComError, chesscom_error)
    return app


app = create_app(get_settings())
