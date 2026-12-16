"""What the coach may say about the player's other games, as finished sentences.

`player_summary` is for every conversation. `history_of_move` picks the few
facts that belong to one move, so that the coach can connect a mistake to a habit.
Percentages are whole numbers: small models sometimes break a decimal apart.
"""

from collections.abc import Iterator, Sequence

import chess

from app.analysis.classify import ERRORS, Classification
from app.analysis.phase import phase_of
from app.analysis.player_model import Habit, PlayerModel
from app.analysis.profile import MoveStats, opening_family
from app.analysis.weaknesses import Weakness, find_weaknesses
from app.coach.factsheet import AnalyzedGame
from app.coach.study_sheet import MIN_ERRORS, MIN_GAMES, MIN_MOVES, WEAKNESSES, change, opening_result

MAX_FACTS = 3
# A phase or a short clock is worth mentioning if the share of errors is this many times the usual one.
CLEARLY_WORSE = 1.2


def player_summary(model: PlayerModel, with_habits: bool = True) -> list[str]:
    """The student in a few sentences. `with_habits` adds what goes wrong most often."""
    profile = model.all_time
    games = f"your last {profile.results.games} games"
    found = [f"In {games}, you won {profile.results.wins}, drew {profile.results.draws} and lost {profile.results.losses}."]
    phases = [phase for phase in profile.by_phase if phase.moves >= MIN_MOVES]
    if len(phases) > 1:
        worst = max(phases, key=lambda phase: phase.error_pct)
        best = min(phases, key=lambda phase: phase.error_pct)
        found.append(f"Your weakest phase is the {worst.phase}: {worst.error_pct:.0f}% of your moves there are errors.")
        found.append(f"Your strongest phase is the {best.phase}: {best.error_pct:.0f}% of your moves there are errors.")
    if not with_habits:
        return found
    habits = [habit for habit in model.habits if habit.count >= MIN_ERRORS]
    for habit in habits[:2]:
        found.append(f"{how_often(habit, model)}.")
    changes = [sentence for habit in habits if (sentence := change(habit, model))]
    return found + changes[:1]


def history_of_move(model: PlayerModel, game: AnalyzedGame, ply: int, focus: Sequence[Weakness] = ()) -> list[str]:
    """Up to 3 facts from the player's other games that fit this move of theirs. Weaknesses in `focus` come first."""
    before, after = game.positions[ply - 1], game.positions[ply]
    reviewed = game.review.moves[ply - 1]
    if reviewed.classification == Classification.FORCED:
        return []
    facts: list[str] = []
    if reviewed.classification in ERRORS:
        weaknesses = find_weaknesses(before, after, game.lines[ply - 1][0], game.lines[ply][0])
        facts += _habits(model, weaknesses, focus)
        facts += _circumstances(model, game, before, ply)
    elif reviewed.classification == Classification.BOOK:
        facts += _opening(model, game, before.turn)
    return facts[:MAX_FACTS]


def how_often(habit: Habit, model: PlayerModel) -> str:
    """Without the period at the end."""
    what = WEAKNESSES[habit.weakness][1]
    return f"{what} {habit.count} times, in {habit.games} of your last {model.all_time.results.games} games"


def _habits(model: PlayerModel, weaknesses: Sequence[Weakness], focus: Sequence[Weakness]) -> Iterator[str]:
    known = {habit.weakness: habit for habit in model.habits if habit.count >= MIN_ERRORS}
    for weakness in sorted(weaknesses, key=lambda weakness: weakness not in focus):
        if not (habit := known.get(weakness)):
            continue
        yield f"{how_often(habit, model)}."
        if habit.typical:
            count = habit.typical.count
            times = f"All {count}" if count == habit.count else f"{count} of the {habit.count}"
            yield f"{times} times were {habit.typical.piece} moves in the {habit.typical.phase}."
        if sentence := change(habit, model):
            yield sentence


def _circumstances(model: PlayerModel, game: AnalyzedGame, before: chess.Board, ply: int) -> Iterator[str]:
    profile = model.all_time
    if game.times[ply - 1].in_time_trouble and profile.clock and _is_worse(profile.clock.low, profile.clock.other):
        yield (
            f"With under 10% of your clock left, {profile.clock.low.error_pct:.0f}% of your moves are errors, "
            f"compared with {profile.clock.other.error_pct:.0f}% when you have more time."
        )
    phase = phase_of(before, ply)
    stats = next((stats for stats in profile.by_phase if stats.phase == phase), None)
    if stats and _is_worse(stats, profile.moves):
        yield f"In the {phase}, {stats.error_pct:.0f}% of your moves are errors, compared with {profile.moves.error_pct:.0f}% overall."


def _opening(model: PlayerModel, game: AnalyzedGame, color: chess.Color) -> Iterator[str]:
    family, side = opening_family(game.game.opening), chess.COLOR_NAMES[color]
    for row in model.all_time.by_opening:
        if (row.name, row.side) == (family, side) and row.games >= MIN_GAMES:
            yield opening_result(row)


def _is_worse(stats: MoveStats, usual: MoveStats) -> bool:
    return stats.moves >= MIN_MOVES and stats.error_pct >= CLEARLY_WORSE * usual.error_pct

