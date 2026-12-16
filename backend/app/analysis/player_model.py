"""What the coach knows about a player from all their analyzed games, and how it changes over time.

Plain arithmetic like the profile. The profile describes the latest games; this
compares the last 30 days with everything before them.
"""

import time
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from math import sqrt
from typing import Literal

from pydantic import BaseModel

from app.analysis.classify import ERRORS
from app.analysis.phase import Phase
from app.analysis.profile import PlayedGame, Profile, build_profile
from app.analysis.weaknesses import Weakness

RECENT_DAYS = 30
MAX_EXAMPLES = 20
# A puzzle needs a clear mistake, not an inaccuracy.
CLEAR_MISTAKE = 0.10
# Below this many expected cases, or games, no change can be told from chance.
MIN_EXPECTED = 2
MIN_GAMES_TO_COMPARE = 10
# How far from the expected number of cases a change starts, in standard deviations of a rare event.
CLEAR_CHANGE = 1.3
# A habit is typical for a piece if most of its cases have that piece in common.
TYPICAL_SHARE = 0.5
MIN_TYPICAL = 3

Trend = Literal["better", "worse", "steady"]


class Typical(BaseModel):
    """What at least half of the cases have in common."""

    piece: str
    phase: Phase
    count: int


class Habit(BaseModel):
    """One weakness over all games and in the last 30 days."""

    weakness: Weakness
    count: int
    games: int
    recent_count: int
    typical: Typical | None
    # None if there are too few games to tell.
    trend: Trend | None


class Month(BaseModel):
    """`month` is written like "2026-05"."""

    month: str
    games: int
    accuracy: float | None
    blunders_per_game: float
    hanging_per_game: float


class Example(BaseModel):
    """One of the player's own mistakes, to practice with."""

    game_id: str
    ply: int


class PlayerModel(BaseModel):
    username: str
    all_time: Profile
    # The last 30 days. None if there are no games in them.
    recent: Profile | None
    habits: list[Habit]
    # Oldest first. Months without games are left out.
    months: list[Month]
    # The clearest mistakes for each weakness, the costliest first.
    examples: dict[Weakness, list[Example]]


def build_player_model(username: str, games: Sequence[PlayedGame], now: float | None = None) -> PlayerModel | None:
    """The model from these games, or None if there are none. `now` is in seconds since 1970."""
    all_time = build_profile(username, games)
    if not all_time:
        return None
    since = (now or time.time()) - RECENT_DAYS * 24 * 3600
    recent = [played for played in games if played.game.end_time >= since]
    return PlayerModel(
        username=username,
        all_time=all_time,
        recent=build_profile(username, recent),
        habits=[
            _habit(found.weakness, found.count, found.games, games, recent) for found in all_time.weaknesses
        ],
        months=_months(username, games),
        examples=_examples(games),
    )


def _habit(
    weakness: Weakness, count: int, in_games: int, games: Sequence[PlayedGame], recent: Sequence[PlayedGame]
) -> Habit:
    cases = [move for played in games for move in played.moves if weakness in move.weaknesses]
    recent_count = sum(weakness in move.weaknesses for played in recent for move in played.moves)
    (piece, phase), common = Counter((move.piece, move.phase) for move in cases).most_common(1)[0]
    is_typical = common >= max(MIN_TYPICAL, TYPICAL_SHARE * count)
    return Habit(
        weakness=weakness,
        count=count,
        games=in_games,
        recent_count=recent_count,
        typical=Typical(piece=piece, phase=phase, count=common) if is_typical else None,
        trend=trend_of(count - recent_count, len(games) - len(recent), recent_count, len(recent)),
    )


def trend_of(count_before: int, games_before: int, count_now: int, games_now: int) -> Trend | None:
    """Compares how often something happened per game. Small differences are chance, so they count as steady."""
    if min(games_before, games_now) < MIN_GAMES_TO_COMPARE:
        return None
    expected = count_before / games_before * games_now
    if max(expected, count_now) < MIN_EXPECTED:
        return None
    change = count_now - expected
    if abs(change) < CLEAR_CHANGE * sqrt(max(expected, 1)):
        return "steady"
    return "worse" if change > 0 else "better"


def _months(username: str, games: Sequence[PlayedGame]) -> list[Month]:
    groups: dict[str, list[PlayedGame]] = defaultdict(list)
    for played in games:
        groups[datetime.fromtimestamp(played.game.end_time, UTC).strftime("%Y-%m")].append(played)
    months = []
    for month, group in sorted(groups.items()):
        profile = build_profile(username, group)
        hanging = sum(Weakness.HANGING_PIECE in move.weaknesses for played in group for move in played.moves)
        months.append(
            Month(
                month=month,
                games=len(group),
                accuracy=profile.results.accuracy,
                blunders_per_game=profile.blunders_per_game,
                hanging_per_game=round(hanging / len(group), 1),
            )
        )
    return months


def _examples(games: Sequence[PlayedGame]) -> dict[Weakness, list[Example]]:
    mistakes = sorted(
        (
            (move.ep_loss, played.game.end_time, played.game.id, move)
            for played in games
            for move in played.moves
            if move.classification in ERRORS and move.ep_loss >= CLEAR_MISTAKE
        ),
        key=lambda mistake: mistake[:3],
        reverse=True,
    )
    examples: dict[Weakness, list[Example]] = {}
    for _, _, game_id, move in mistakes:
        for weakness in move.weaknesses:
            found = examples.setdefault(weakness, [])
            if len(found) < MAX_EXAMPLES:
                found.append(Example(game_id=game_id, ply=move.ply))
    return examples
