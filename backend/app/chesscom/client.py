"""Client for the Chess.com Published-Data API.

Requests run one at a time, as Chess.com asks, and responses are cached in
SQLite. A cached response is used as is for an hour and then revalidated with
its ETag, so an unchanged archive is never downloaded twice.
"""

import asyncio
import json
import logging
import re
import time
from typing import Any

import httpx
from sqlalchemy import Engine
from sqlmodel import Session

from app.db import CachedResponse

log = logging.getLogger("uvicorn.error")

BASE_URL = "https://api.chess.com/pub"
CACHE_TTL_S = 3600
MAX_ATTEMPTS = 4
USERNAME = re.compile(r"[A-Za-z0-9_-]{2,30}")

PLACEHOLDER_CONTACT = "you@example.com"
GENERIC_USER_AGENT = "chess-coach/0.1"


class ChessComError(Exception):
    """An error whose message can be shown to the user."""

    status_code = 502


class PlayerNotFound(ChessComError):
    status_code = 404


def user_agent(configured: str) -> str:
    """Never present the placeholder address to Chess.com as a real contact."""
    if PLACEHOLDER_CONTACT in configured:
        log.warning("CHESSCOM_USER_AGENT has no contact address. Add yours to .env; Chess.com asks for one.")
        return GENERIC_USER_AGENT
    return configured


class ChessComClient:
    def __init__(self, http: httpx.AsyncClient, engine: Engine):
        self._http = http
        self._engine = engine
        self._one_at_a_time = asyncio.Lock()

    async def profile(self, username: str) -> dict[str, Any]:
        return await self._player(username)

    async def stats(self, username: str) -> dict[str, Any]:
        return await self._player(username, "/stats")

    async def archives(self, username: str) -> list[str]:
        """Monthly archive URLs, newest first."""
        return (await self._player(username, "/games/archives"))["archives"][::-1]

    async def archive(self, url: str) -> list[dict[str, Any]]:
        """The games of one month, newest first."""
        games = (await self._get(url))["games"]
        return sorted(games, key=lambda game: game["end_time"], reverse=True)

    async def _player(self, username: str, path: str = "") -> dict[str, Any]:
        not_found = PlayerNotFound(f'There is no Chess.com player named "{username}". Check the spelling.')
        if not USERNAME.fullmatch(username):
            raise not_found
        try:
            return await self._get(f"{BASE_URL}/player/{username.lower()}{path}")
        except PlayerNotFound:
            raise not_found from None

    async def _get(self, url: str) -> dict[str, Any]:
        async with self._one_at_a_time:
            with Session(self._engine) as session:
                cached = session.get(CachedResponse, url)
                if cached and time.time() - cached.fetched_at < CACHE_TTL_S:
                    return json.loads(cached.body)

                headers = {"If-None-Match": cached.etag} if cached and cached.etag else {}
                try:
                    response = await self._request(url, headers)
                except ChessComError as error:
                    if cached and not isinstance(error, PlayerNotFound):
                        log.warning("Using an older copy of %s: %s", url, error)
                        return json.loads(cached.body)
                    raise

                if cached and response.status_code == httpx.codes.NOT_MODIFIED:
                    cached.fetched_at = time.time()
                else:
                    cached = CachedResponse(
                        url=url, body=response.text, etag=response.headers.get("ETag"), fetched_at=time.time()
                    )
                body = cached.body
                session.merge(cached)
                session.commit()
                return json.loads(body)

    async def _request(self, url: str, headers: dict[str, str]) -> httpx.Response:
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = await self._http.get(url, headers=headers)
            except httpx.HTTPError as error:
                log.warning("Chess.com request failed: %r", error)
                raise ChessComError("Chess.com could not be reached. Check your connection and try again.") from error

            if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                if attempt < MAX_ATTEMPTS - 1:
                    await asyncio.sleep(_retry_delay(response, attempt))
                continue
            if response.status_code in (httpx.codes.NOT_FOUND, httpx.codes.GONE):
                raise PlayerNotFound("Chess.com has no data at this address.")
            if response.is_success or response.status_code == httpx.codes.NOT_MODIFIED:
                return response
            raise ChessComError(f"Chess.com answered with an error ({response.status_code}). Try again in a minute.")
        raise ChessComError("Chess.com is limiting requests right now. Try again in a minute.")


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After", "")
    return min(float(retry_after), 30) if retry_after.isdigit() else 2.0**attempt
