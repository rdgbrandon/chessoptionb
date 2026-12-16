"""Counts what a player's recent games have in common. Plain arithmetic: the coach may only cite these numbers.

Numbers are rounded here and nowhere else, so that the page, the study plan and
the check of the study plan all see the same ones.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.analysis.classify import ERRORS, Classification
from app.analysis.phase import Phase
from app.analysis.records import MoveRecord
from app.analysis.weaknesses import Weakness
from app.analysis.winprob import move_accuracy
from app.schemas import GameListItem, Side

PHASES: tuple[Phase, ...] = ("opening", "middlegame", "endgame")
# "Sicilian Defense Open Variation" belongs to the Sicilian Defense.
OPENING_FAMILY = re.compile(r".*?\b(?:Defense|Game|Opening|Attack|System|Gambit(?: Accepted| Declined)?)\b")
UNKNOWN_OPENING = "Unknown opening"


@dataclass(frozen=True)
class PlayedGame:
    """One game from the player's side, with their moves."""

    game: GameListItem
    moves: list[MoveRecord]


class Results(BaseModel):
    games: int
    wins: int
    draws: int
    losses: int
    # Wins plus half the draws, as a percentage of the games.
    score_pct: int
    # The average of the games' approximate accuracies. None if no move counts.
    accuracy: float | None


class GroupResults(Results):
    name: str


class OpeningResults(GroupResults):
    side: Side


class MoveStats(BaseModel):
    """How well a set of moves was played. Forced moves are left out."""

    moves: int
    errors: int
    blunders: int
    error_pct: float
    blunder_pct: float
    accuracy: float | None
    # Expected points given away per 100 moves; 1 point is a whole game.
    points_lost_per_100: float


class PhaseStats(MoveStats):
    phase: Phase


class ClockStats(BaseModel):
    """Moves made with under 10% of the clock left, compared with all others."""

    low: MoveStats
    other: MoveStats


class WeaknessStats(BaseModel):
    weakness: Weakness
    # How often it happened, and in how many of the games.
    count: int
    games: int
    # Expected points that these errors gave away in total.
    points_lost: float


class RatingPoint(BaseModel):
    end_time: int
    rating: int


class RatingTrend(BaseModel):
    """The rating after each game of one time class, oldest first."""

    time_class: str
    points: list[RatingPoint]
    change: int


class Profile(BaseModel):
    """A player's recent games in numbers."""

    username: str
    first_game: int
    last_game: int
    results: Results
    moves: MoveStats
    # Errors with at least one known weakness. The others have no simple cause.
    errors_explained: int
    blunders_per_game: float
    by_color: list[GroupResults]
    by_time_class: list[GroupResults]
    by_opening: list[OpeningResults]
    by_phase: list[PhaseStats]
    # None if no game had a clock, or if the player never ran low.
    clock: ClockStats | None
    weaknesses: list[WeaknessStats]
    ratings: list[RatingTrend]


def build_profile(username: str, games: Sequence[PlayedGame]) -> Profile | None:
    """The statistics of these games, or None if there are none."""
    if not games:
        return None
    games = sorted(games, key=lambda played: played.game.end_time)
    moves = [move for played in games for move in played.moves]
    overall = move_stats(moves)
    return Profile(
        username=username,
        first_game=games[0].game.end_time,
        last_game=games[-1].game.end_time,
        results=Results(**_results(games)),
        moves=overall,
        errors_explained=sum(bool(move.weaknesses) for move in moves),
        blunders_per_game=round(overall.blunders / len(games), 1),
        by_color=sorted(_group(games, lambda game: game.side), key=lambda row: row.name, reverse=True),
        by_time_class=_group(games, lambda game: game.time_class),
        by_opening=_by_opening(games),
        by_phase=[
            PhaseStats(phase=phase, **move_stats(in_phase).model_dump())
            for phase in PHASES
            if (in_phase := [move for move in moves if move.phase == phase])
        ],
        clock=_clock(moves),
        weaknesses=_weaknesses(games),
        ratings=_ratings(games),
    )


def opening_family(name: str | None) -> str:
    # Chess.com calls an opening that it does not know "Undefined".
    if not name or name == "Undefined":
        return UNKNOWN_OPENING
    match = OPENING_FAMILY.match(name)
    return match[0] if match else name


def move_stats(moves: Iterable[MoveRecord]) -> MoveStats:
    counted = [move for move in moves if move.classification != Classification.FORCED]
    errors = [move for move in counted if move.classification in ERRORS]
    blunders = [move for move in counted if move.classification == Classification.BLUNDER]
    total = max(len(counted), 1)
    return MoveStats(
        moves=len(counted),
        errors=len(errors),
        blunders=len(blunders),
        error_pct=round(100 * len(errors) / total, 1),
        blunder_pct=round(100 * len(blunders) / total, 1),
        accuracy=_accuracy(counted),
        points_lost_per_100=round(100 * sum(move.ep_loss for move in counted) / total, 1),
    )


def _accuracy(moves: Iterable[MoveRecord]) -> float | None:
    values = [move_accuracy(100 * move.ep_loss) for move in moves if move.classification != Classification.FORCED]
    return round(sum(values) / len(values), 1) if values else None


def _results(games: Sequence[PlayedGame]) -> dict:
    outcomes = Counter(played.game.outcome for played in games)
    accuracies = [accuracy for played in games if (accuracy := _accuracy(played.moves)) is not None]
    return {
        "games": len(games),
        "wins": outcomes["win"],
        "draws": outcomes["draw"],
        "losses": outcomes["loss"],
        "score_pct": round(100 * (outcomes["win"] + outcomes["draw"] / 2) / len(games)),
        "accuracy": round(sum(accuracies) / len(accuracies), 1) if accuracies else None,
    }


def _split(games: Sequence[PlayedGame], key: Callable[[GameListItem], object]) -> list[tuple]:
    """(key, games) for every value of `key`, the largest group first."""
    groups: dict[object, list[PlayedGame]] = {}
    for played in games:
        groups.setdefault(key(played.game), []).append(played)
    return sorted(groups.items(), key=lambda group: -len(group[1]))


def _group(games: Sequence[PlayedGame], key: Callable[[GameListItem], str]) -> list[GroupResults]:
    return [GroupResults(name=name, **_results(group)) for name, group in _split(games, key)]


def _by_opening(games: Sequence[PlayedGame]) -> list[OpeningResults]:
    return [
        OpeningResults(name=name, side=side, **_results(group))
        for (name, side), group in _split(games, lambda game: (opening_family(game.opening), game.side))
    ]


def _clock(moves: Sequence[MoveRecord]) -> ClockStats | None:
    low = [move for move in moves if move.low_on_time]
    if not low:
        return None
    return ClockStats(low=move_stats(low), other=move_stats(move for move in moves if move.low_on_time is False))


def _weaknesses(games: Sequence[PlayedGame]) -> list[WeaknessStats]:
    """The most frequent first."""
    found = []
    for weakness in Weakness:
        by_game = [[move for move in played.moves if weakness in move.weaknesses] for played in games]
        if errors := [move for moves in by_game for move in moves]:
            found.append(
                WeaknessStats(
                    weakness=weakness,
                    count=len(errors),
                    games=sum(bool(moves) for moves in by_game),
                    points_lost=round(sum(move.ep_loss for move in errors), 1),
                )
            )
    return sorted(found, key=lambda stats: -stats.count)


def _ratings(games: Sequence[PlayedGame]) -> list[RatingTrend]:
    return [
        RatingTrend(
            time_class=time_class,
            points=[RatingPoint(end_time=played.game.end_time, rating=played.game.rating) for played in group],
            change=group[-1].game.rating - group[0].game.rating,
        )
        for time_class, group in _split(games, lambda game: game.time_class)
    ]
