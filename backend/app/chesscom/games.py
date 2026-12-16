"""Turns Chess.com archive entries into games the app can review."""

import asyncio
import io
import re
from itertools import islice
from typing import Any

import chess.pgn

from app.chesscom.client import ChessComClient
from app.db import Game

# Stops a search through years of variant-only archives.
MAX_ARCHIVES = 24


def opening_name(eco_url: str | None) -> str | None:
    """'.../Sicilian-Defense-Open-2...d6-3.d4' -> 'Sicilian Defense Open'."""
    if not eco_url:
        return None
    slug = eco_url.rsplit("/", 1)[-1]
    # Digits belong to the move list only after a hyphen: "with-1-e4...c6" ends in "e4".
    return re.sub(r"(-\d+)?\..*$", "", slug).replace("-", " ").strip() or None


def has_moves(pgn: str) -> bool:
    game = chess.pgn.read_game(io.StringIO(pgn))
    return game is not None and game.next() is not None


def to_game(raw: dict[str, Any]) -> Game | None:
    """Return None for anything that cannot be reviewed: variants and games without moves."""
    if raw.get("rules") != "chess" or not has_moves(raw.get("pgn", "")):
        return None
    white, black = raw["white"], raw["black"]
    return Game(
        id=raw["uuid"],
        url=raw["url"],
        pgn=raw["pgn"],
        white_name=white["username"],
        white_rating=white["rating"],
        white_result=white["result"],
        black_name=black["username"],
        black_rating=black["rating"],
        black_result=black["result"],
        time_class=raw["time_class"],
        time_control=raw["time_control"],
        end_time=raw["end_time"],
        opening=opening_name(raw.get("eco")),
    )


async def recent_games(
    client: ChessComClient, username: str, limit: int, months: int | None = MAX_ARCHIVES
) -> list[Game]:
    """The player's latest reviewable games, newest first. `months` is how far back to look; None means everything."""
    games: list[Game] = []
    for url in (await client.archives(username))[:months]:
        # Reading a month of PGNs can take a second, which must not hold up other requests.
        games += await asyncio.to_thread(_reviewable, await client.archive(url), limit - len(games))
        if len(games) >= limit:
            break
    return games


def _reviewable(raw_games: list[dict[str, Any]], limit: int) -> list[Game]:
    return list(islice(filter(None, map(to_game, raw_games)), limit))
