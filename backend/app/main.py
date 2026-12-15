"""FastAPI entry point. Every route lives under /api so the frontend can proxy one prefix."""

from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlmodel import Session

from app.chesscom.client import ChessComClient, ChessComError, user_agent
from app.chesscom.games import recent_games
from app.config import Settings, get_settings
from app.db import Game, create_database
from app.schemas import GameDetail, GameListItem, PlayerSummary

TIME_CLASSES = ("rapid", "blitz", "bullet", "daily")

api = APIRouter(prefix="/api")


def get_client(request: Request) -> ChessComClient:
    return request.app.state.chesscom


def get_session(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


Client = Annotated[ChessComClient, Depends(get_client)]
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


@api.get("/games/{game_id}")
async def game(game_id: str, session: Database) -> GameDetail:
    found = session.get(Game, game_id)
    if not found:
        raise HTTPException(404, "This game has not been imported yet. Open it from the player's game list.")
    return GameDetail.model_validate(found, from_attributes=True)


async def chesscom_error(_: Request, error: ChessComError) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=error.status_code)


def create_app(settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """Build the app. Tests pass a transport that stands in for Chess.com."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = create_database(settings.database_file)
        async with httpx.AsyncClient(
            headers={"User-Agent": user_agent(settings.chesscom_user_agent)},
            timeout=15,
            follow_redirects=True,
            transport=transport,
        ) as http:
            app.state.chesscom = ChessComClient(http, app.state.engine)
            yield
        app.state.engine.dispose()

    app = FastAPI(title="Chess Coach API", version="0.2.0", lifespan=lifespan)
    app.include_router(api)
    app.add_exception_handler(ChessComError, chesscom_error)
    return app


app = create_app(get_settings())
