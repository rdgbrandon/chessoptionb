"""Turns Chess.com archive entries into games the app can review."""

import io
import re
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


async def recent_games(client: ChessComClient, username: str, limit: int) -> list[Game]:
    """The player's latest reviewable games, newest first."""
    games: list[Game] = []
    for url in (await client.archives(username))[:MAX_ARCHIVES]:
        for raw in await client.archive(url):
            if game := to_game(raw):
                games.append(game)
                if len(games) == limit:
                    return games
    return games
