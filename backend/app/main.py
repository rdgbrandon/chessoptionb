"""FastAPI entry point. Every route lives under /api so the frontend can proxy one prefix."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import chess
import httpx
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlmodel import Session

from app.analysis.human_model import HumanModel, load_human_model, predict_move
from app.analysis.openings import book_positions
from app.analysis.profile import Profile
from app.analysis.review import game_positions, review_game
from app.analysis.weaknesses import Weakness
from app.chesscom.client import ChessComClient, ChessComError, user_agent
from app.chesscom.games import recent_games
from app.coach import keys
from app.coach.coach import Coach, Event, Relationship
from app.coach.factsheet import AnalyzedGame
from app.coach.personas import Persona, PersonaText
from app.coach.providers import create_provider
from app.coach.providers.base import Provider, ProviderError
from app.coach.roster import NewCoach, Roster, Unsuitable
from app.coach.tools import ToolBox
from app.config import Settings, get_settings
from app.db import Game, create_database, store
from app.engine.stockfish import EnginePool, EngineUnavailable
from app.practice import Attempt, Puzzle, Verdict, judge, puzzles
from app.profiles import LearnedSoFar, Profiles
from app.schemas import (
    ApiKey,
    ChatRequest,
    CoachDescription,
    Features,
    GameDetail,
    GameListItem,
    HumanMove,
    LanguageModel,
    PlayerSummary,
    StudentSide,
    WithCoach,
)

TIME_CLASSES = ("rapid", "blitz", "bullet", "daily")

api = APIRouter(prefix="/api")


def get_client(request: Request) -> ChessComClient:
    return request.app.state.chesscom


def get_engines(request: Request) -> EnginePool:
    return request.app.state.engines


def get_coach(request: Request) -> Coach:
    return request.app.state.coach


def get_roster(request: Request) -> Roster:
    return request.app.state.roster


def get_profiles(request: Request) -> Profiles:
    return request.app.state.profiles


def get_human_model(request: Request) -> HumanModel | None:
    return request.app.state.human_model


def get_llm(request: Request) -> Provider:
    return request.app.state.llm


def coach_allowed(request: Request, country: Annotated[str | None, Header(alias="x-vercel-ip-country")] = None) -> None:
    """Refuse where the site may not offer its language model. Vercel names the visitor's country in this header."""
    if country and country in request.app.state.blocked_countries:
        raise HTTPException(403, "The coach is not available in your country yet. Reviews and statistics work as usual.")


def get_session(request: Request):
    with Session(request.app.state.database) as session:
        yield session


Client = Annotated[ChessComClient, Depends(get_client)]
Engines = Annotated[EnginePool, Depends(get_engines)]
TheCoach = Annotated[Coach, Depends(get_coach)]
Coaches = Annotated[Roster, Depends(get_roster)]
PlayerProfiles = Annotated[Profiles, Depends(get_profiles)]
Humans = Annotated[HumanModel | None, Depends(get_human_model)]
Llm = Annotated[Provider, Depends(get_llm)]
# For every route that asks the language model.
ASKS_THE_COACH = [Depends(coach_allowed)]
Database = Annotated[Session, Depends(get_session)]


@api.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@api.get("/features")
async def features(request: Request, human_model: Humans, llm: Llm) -> Features:
    return Features(
        human_model=human_model is not None,
        language_model=LanguageModel.of(llm),
        accepts_key=bool(request.app.state.settings.key_file),
    )


@api.put("/api-key")
async def use_api_key(
    entered: ApiKey, request: Request, origin: Annotated[str | None, Header()] = None
) -> LanguageModel:
    """Use an API key from now on. Only for the person at the computer that runs the app, never on a public site."""
    settings: Settings = request.app.state.settings
    if not settings.key_file or not keys.is_from_this_computer(origin):
        raise HTTPException(403, "A key can only be entered on the computer that runs the app, at http://localhost:5173.")
    key = entered.key.strip()
    if not keys.looks_like_a_key(key):
        raise HTTPException(422, "This does not look like an API key. Copy the whole key and nothing else.")
    settings, lines = keys.with_key(settings, entered.vendor, key)
    try:
        llm = await keys.try_out(settings)
    except ProviderError as error:
        raise HTTPException(422, str(error)) from error
    try:
        keys.save(Path(settings.key_file), lines)
    except OSError as error:
        raise HTTPException(500, f"The key works, but it could not be saved in {settings.key_file}.") from error
    request.app.state.settings = settings
    use_language_model(request.app, llm)
    return LanguageModel.of(llm)


def use_language_model(app: FastAPI, llm: Provider) -> None:
    app.state.llm = llm
    app.state.coach = Coach(llm, app.state.database, app.state.human_model)
    app.state.roster = Roster(llm, app.state.database)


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
    username: str,
    client: Client,
    session: Database,
    profiles: PlayerProfiles,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[GameListItem]:
    games = await recent_games(client, username, limit)
    items = [GameListItem.for_player(game, username) for game in games]
    store(session, *games)
    profiles.catch_up(username)
    return items


@api.get("/coaches")
async def coaches(roster: Coaches, own: Annotated[list[str], Query(max_length=50)] = []) -> list[Persona]:
    """The coaches that come with the app, and the `own` ones of the user, by id."""
    return roster.all(own)


@api.post("/coaches", dependencies=ASKS_THE_COACH)
async def create_coach(request: CoachDescription, roster: Coaches) -> NewCoach:
    """Have the model invent a coach from a description."""
    if request.replaces:
        custom_coach(request.replaces, roster)
    try:
        return await roster.create(request.description, request.replaces)
    except Unsuitable as error:
        raise HTTPException(422, str(error)) from error
    except ProviderError as error:
        raise HTTPException(503, str(error)) from error


@api.put("/coaches/{coach_id}")
async def edit_coach(coach_id: str, changes: PersonaText, roster: Coaches) -> Persona:
    """Change a coach by hand. The same rules apply as for a coach from the model."""
    coach = custom_coach(coach_id, roster)
    return roster.save(Persona(**changes.model_dump(), **coach.model_dump(include={"id", "created_by", "source_prompt"})))


def find_coach(coach_id: str, roster: Roster) -> Persona:
    coach = roster.find(coach_id)
    if not coach:
        raise HTTPException(404, "This coach does not exist any more. Choose another one.")
    return coach


def custom_coach(coach_id: str, roster: Roster) -> Persona:
    coach = find_coach(coach_id, roster)
    if coach.created_by == "preset":
        raise HTTPException(403, "The coaches that come with the app cannot be changed.")
    return coach


@api.post("/players/{username}/profile")
async def player_profile(username: str, profiles: PlayerProfiles) -> StreamingResponse:
    """Server-sent events: `progress` after each game, `profile` with the statistics so far, then `done` or `error`.

    Analyzes the player's latest games in the background. That goes on if the client leaves.
    """
    return event_stream(profile_events(username, profiles))


async def profile_events(username: str, profiles: Profiles) -> AsyncIterator[str]:
    async for step in profiles.follow(username):
        yield server_event("progress", {"done": step.done, "total": step.total})
        if profile := profiles.load(username):
            yield server_event("profile", profile.model_dump(mode="json"))
        if step.error:
            yield server_event("error", {"detail": step.error})
        elif step.finished:
            yield server_event("done", {})


@api.post("/players/{username}/study-plan", dependencies=ASKS_THE_COACH)
async def study_plan(
    username: str, request: WithCoach, profiles: PlayerProfiles, coach: TheCoach, roster: Coaches
) -> StreamingResponse:
    """Server-sent events as in `coach_events`, without the key moments."""
    persona = find_coach(request.coach, roster)
    profile = profiles.load(username)
    if not profile:
        raise HTTPException(404, "None of this player's games have been analyzed yet. Open the profile page first.")
    return event_stream(plan_events(profile, coach, Relationship(persona, profiles.remembered(username))))


async def plan_events(profile: Profile, coach: Coach, relationship: Relationship) -> AsyncIterator[str]:
    async for event in coach.study_plan(profile, relationship):
        yield server_event(event.name, event.data)


@api.get("/players/{username}/history")
async def player_history(username: str, profiles: PlayerProfiles) -> LearnedSoFar:
    """What the coach has learned from the player's older games, and whether it is still learning."""
    model, progress = profiles.remembered(username), profiles.learning(username)
    games = model.all_time.results.games if model else 0
    return LearnedSoFar(
        games=max(games, progress.done) if progress else games,
        total=progress.total if progress else games,
        is_learning=progress is not None,
        model=model,
    )


@api.get("/players/{username}/puzzles/{weakness}")
async def player_puzzles(
    username: str, weakness: Weakness, request: Request, profiles: PlayerProfiles, engines: Engines
) -> list[Puzzle]:
    """The player's own clearest mistakes of one kind."""
    model = profiles.remembered(username)
    if not model:
        raise HTTPException(404, "The coach does not know this player yet. Open the profile page first.")
    try:
        return await puzzles(model, weakness, request.app.state.database, engines)
    except EngineUnavailable as error:
        raise HTTPException(503, str(error)) from error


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


@api.post("/games/{game_id}/moves/{ply}/try")
async def try_move(game: ImportedGame, ply: int, attempt: Attempt, engines: Engines) -> Verdict:
    """Have Stockfish check another move instead of the one that was played."""
    positions = game_positions(game.pgn)
    if not 1 <= ply < len(positions):
        raise HTTPException(404, "This game has no such move.")
    move = chess.Move.from_uci(attempt.move)
    if move not in positions[ply - 1].legal_moves:
        raise HTTPException(422, "This move is not legal here.")
    try:
        return await judge(positions[ply - 1], move, engines)
    except EngineUnavailable as error:
        raise HTTPException(503, str(error)) from error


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


def relationship_with(game: Game, request: StudentSide, roster: Roster, profiles: Profiles) -> Relationship:
    """The chosen coach, with what is known about the player on the student's side."""
    username = game.white_name if request.is_white else game.black_name
    return Relationship(find_coach(request.coach, roster), profiles.remembered(username))


@api.post("/games/{game_id}/moves/{ply}/explain", dependencies=ASKS_THE_COACH)
async def explain_move(
    game: ImportedGame,
    ply: int,
    student: StudentSide,
    engines: Engines,
    coach: TheCoach,
    roster: Coaches,
    profiles: PlayerProfiles,
) -> StreamingResponse:
    """Server-sent events, see `coach_events`."""
    if not 1 <= ply < len(game_positions(game.pgn)):
        raise HTTPException(404, "This game has no such move.")
    relationship = relationship_with(game, student, roster, profiles)

    def answer(analyzed: AnalyzedGame) -> AsyncIterator[Event]:
        toolbox = ToolBox(analyzed, engines, student.is_white)
        return coach.explain(analyzed, ply, toolbox, student.is_white, relationship)

    return event_stream(coach_events(game, engines, answer))


@api.post("/games/{game_id}/summary", dependencies=ASKS_THE_COACH)
async def summarize_game(
    game: ImportedGame,
    student: StudentSide,
    engines: Engines,
    coach: TheCoach,
    roster: Coaches,
    profiles: PlayerProfiles,
) -> StreamingResponse:
    """Server-sent events: `moments` with the key moments, then as in `coach_events`."""
    relationship = relationship_with(game, student, roster, profiles)
    return event_stream(
        coach_events(game, engines, lambda analyzed: coach.summarize(analyzed, student.is_white, relationship))
    )


@api.post("/games/{game_id}/chat", dependencies=ASKS_THE_COACH)
async def chat(
    game: ImportedGame,
    question: ChatRequest,
    engines: Engines,
    coach: TheCoach,
    roster: Coaches,
    profiles: PlayerProfiles,
) -> StreamingResponse:
    """Server-sent events, see `coach_events`."""
    if question.turns[-1].role != "user":
        raise HTTPException(422, "The last turn must be a question.")
    if question.ply >= len(game_positions(game.pgn)):
        raise HTTPException(404, "This game has no such move.")
    relationship = relationship_with(game, question, roster, profiles)

    def answer(analyzed: AnalyzedGame) -> AsyncIterator[Event]:
        toolbox = ToolBox(analyzed, engines, question.is_white)
        return coach.chat(analyzed, question.ply, question.turns, toolbox, question.is_white, relationship)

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
            app.state.profiles = Profiles(
                app.state.chesscom,
                app.state.engines,
                app.state.database,
                settings.profile_games,
                settings.history_games,
                settings.engine_pool_size,
            )
            # Loading PyTorch takes seconds.
            app.state.human_model = human_model or await asyncio.to_thread(load_human_model, settings)
            app.state.settings = settings
            use_language_model(app, provider or create_provider(settings))
            app.state.blocked_countries = set(re.findall("[A-Z]{2}", settings.coach_blocked_countries.upper()))
            yield
            await app.state.profiles.close()
            await app.state.engines.close()
        app.state.database.dispose()

    app = FastAPI(title="Chess Coach API", version="0.6.0", lifespan=lifespan)
    app.include_router(api)
    app.add_exception_handler(ChessComError, chesscom_error)
    return app


app = create_app(get_settings())
