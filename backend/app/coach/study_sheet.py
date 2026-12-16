"""Builds the facts for a study plan: what to work on first, and the numbers that show it.

Code ranks the weaknesses by what they cost. Every number comes from the profile
or the player model, and stands in a finished sentence that says what it counts.
"""

from collections.abc import Iterator
from dataclasses import asdict, dataclass

from app.analysis.phase import Phase
from app.analysis.player_model import Habit, PlayerModel
from app.analysis.profile import UNKNOWN_OPENING, OpeningResults, PhaseStats, Profile
from app.analysis.weaknesses import Weakness
from app.coach.personas import DEFAULT, FOCUS_PHASES, Persona, weaknesses_in_focus

MAX_AREAS = 3
# The other places are for phases, openings and the clock, so that a plan is not all tactics.
MAX_WEAKNESSES = 2
# Fewer cases than this can be chance.
MIN_ERRORS = 3
MIN_GAMES = 4
MIN_MOVES = 40
GOOD_SCORE = 60
# How much more a topic counts if it is the coach's specialty.
SPECIALTY = 1.5


@dataclass(frozen=True)
class Training:
    during_games: str
    at_home: str


@dataclass(frozen=True)
class FocusArea:
    name: str
    statistics: list[str]
    training: Training
    # Expected points that the player could win back here, over all games of the profile.
    cost: float


# For each weakness: its name, what happened (followed by how often), and how to train against it.
WEAKNESSES: dict[Weakness, tuple[str, str, Training]] = {
    Weakness.HANGING_PIECE: (
        "leaving pieces hanging",
        "You left a piece hanging",
        Training("Before every move, look at what your opponent could take after it.", "Puzzles about hanging pieces."),
    ),
    Weakness.IGNORED_THREAT: (
        "overlooking threats",
        "You overlooked that a piece was in danger",
        Training(
            "After every move of your opponent, ask what it attacks before you think about your own plans.",
            "Puzzles in which you have to defend.",
        ),
    ),
    Weakness.MISSED_FREE_PIECE: (
        "missing free pieces",
        "You missed a free piece",
        Training("Look at every possible capture before you choose a move.", "Puzzles about hanging pieces."),
    ),
    Weakness.ALLOWED_FORK: (
        "walking into forks",
        "You allowed a fork",
        Training("Before every move, look for a square from which an enemy piece could attack two of yours.", "Puzzles about forks."),
    ),
    Weakness.MISSED_FORK: (
        "missing forks",
        "You missed a fork of your own",
        Training("Look for moves that attack two pieces at once.", "Puzzles about forks."),
    ),
    Weakness.ALLOWED_PIN: (
        "walking into pins",
        "You let a piece be pinned",
        Training("Before every move, check whether it puts a piece on one line with your king.", "Puzzles about pins."),
    ),
    Weakness.BACK_RANK: (
        "a weak back rank",
        "You were hit on your back rank",
        Training("After castling, give your king an escape square before the enemy rooks get active.", "Back-rank puzzles."),
    ),
    Weakness.ALLOWED_MATE: (
        "walking into checkmate",
        "You allowed a forced checkmate",
        Training("Before every move, look at all checks your opponent would have.", "Short checkmate puzzles."),
    ),
    Weakness.MISSED_MATE: (
        "missing checkmates",
        "You missed a forced checkmate",
        Training("When the enemy king is open, look at every check first.", "Short checkmate puzzles."),
    ),
    Weakness.LOST_MATERIAL: (
        "losing material to short tactics",
        "You lost material to a short tactic",
        Training(
            "Before every move, look at the checks and captures your opponent would have after it.", "Mixed tactics puzzles."
        ),
    ),
    Weakness.MISSED_MATERIAL: (
        "missing short tactics",
        "You missed a short tactic that wins material",
        Training("Before every move, look at all your checks and captures first.", "Mixed tactics puzzles."),
    ),
}
PHASES: dict[Phase, Training] = {
    "opening": Training(
        "Develop your pieces and castle before you start an attack.",
        "Stay with a few openings, and look up where each of your last games left the known paths.",
    ),
    "middlegame": Training(
        "Before every move, look at the checks, captures and threats of both sides.",
        "Mixed tactics puzzles, and a look at the first error in the middlegames of your last games.",
    ),
    "endgame": Training(
        "Bring your king to the center as soon as the queens are gone.",
        "Basic endgames against the computer: king and pawn first, then rooks.",
    ),
}
OPENING = Training(
    "Follow the main ideas of this opening instead of memorized moves.",
    "Go through your lost games in this opening and find the first error in each.",
)
CLOCK = Training(
    "Spend less time on the first moves, so that some is left for the hard ones.",
    "Games with a slower time control, or with an increment.",
)


def study_sheet(profile: Profile, model: PlayerModel | None = None, persona: Persona = DEFAULT) -> dict:
    """`model` adds how the weaknesses have changed. The coach's specialties move up."""
    return {
        "overall": list(_overall(profile)),
        "strength": _strength(profile),
        "focus_areas": [
            {"area": area.name, "statistics": area.statistics, **asdict(area.training)}
            for area in focus_areas(profile, model, persona)
        ],
    }


def student_rating(profile: Profile) -> int:
    """The latest rating in the time class played most."""
    return profile.ratings[0].points[-1].rating


def focus_areas(profile: Profile, model: PlayerModel | None = None, persona: Persona = DEFAULT) -> list[FocusArea]:
    """What to work on, the costliest first."""
    weaknesses = sorted(_weaknesses(profile, model, persona), key=lambda area: -area.cost)[:MAX_WEAKNESSES]
    others = [*_phases(profile, persona), *_openings(profile, persona), *_clock(profile, persona)]
    return sorted([*weaknesses, *others], key=lambda area: -area.cost)[:MAX_AREAS]


def change(habit: Habit, model: PlayerModel) -> str | None:
    """Whether a habit got better or worse in the last 30 days. None if there is no clear change."""
    if habit.trend not in ("better", "worse"):
        return None
    _, what, _ = WEAKNESSES[habit.weakness]
    times = "time" if habit.recent_count == 1 else "times"
    direction = "You are improving" if habit.trend == "better" else "This has become more frequent"
    return (
        f"{direction}: in the last 30 days, {what[0].lower()}{what[1:]} {habit.recent_count} {times} "
        f"in {model.recent.results.games} games."
    )


def _overall(profile: Profile) -> Iterator[str]:
    results = profile.results
    yield f"You won {results.wins}, drew {results.draws} and lost {results.losses} of your last {results.games} games."
    if results.accuracy is not None:
        yield f"Your average accuracy is {results.accuracy}%."
    yield f"You make {profile.blunders_per_game} blunders per game."
    trend = profile.ratings[0]
    if len(trend.points) >= MIN_GAMES and trend.change:
        direction = "up" if trend.change > 0 else "down"
        yield f"Your {trend.time_class} rating went {direction} by {abs(trend.change)} points over these games."


def _strength(profile: Profile) -> str:
    openings = [row for row in _known_openings(profile) if row.score_pct >= GOOD_SCORE]
    if openings:
        return opening_result(max(openings, key=lambda row: (row.score_pct, row.games)))
    phases = [phase for phase in profile.by_phase if phase.moves >= MIN_MOVES]
    if phases:
        return _phase_accuracy(max(phases, key=lambda phase: phase.accuracy))
    return ""


def _weaknesses(profile: Profile, model: PlayerModel | None, persona: Persona) -> Iterator[FocusArea]:
    habits = {habit.weakness: habit for habit in model.habits} if model else {}
    specialties = weaknesses_in_focus(persona)
    for found in profile.weaknesses:
        if found.count < MIN_ERRORS:
            continue
        name, what, training = WEAKNESSES[found.weakness]
        statistics = [f"{what} {found.count} times, in {found.games} of your last {profile.results.games} games."]
        if found.weakness in habits and (development := change(habits[found.weakness], model)):
            statistics.append(development)
        yield FocusArea(name, statistics, training, found.points_lost * _weight(found.weakness in specialties))


def _weight(is_specialty: bool) -> float:
    return SPECIALTY if is_specialty else 1


def _phases(profile: Profile, persona: Persona) -> Iterator[FocusArea]:
    """The phase that costs the most beyond the player's own average."""
    average = profile.moves.points_lost_per_100
    phases = [phase for phase in profile.by_phase if phase.moves >= MIN_MOVES and phase.points_lost_per_100 > average]
    specialties = [FOCUS_PHASES.get(topic) for topic in persona.focus]
    for phase in phases:
        yield FocusArea(
            name=f"the {phase.phase}",
            statistics=[
                _phase_accuracy(phase),
                f"In the {phase.phase}, {phase.error_pct}% of your moves are errors.",
            ],
            training=PHASES[phase.phase],
            cost=(phase.points_lost_per_100 - average) * phase.moves / 100 * _weight(phase.phase in specialties),
        )


def _openings(profile: Profile, persona: Persona) -> Iterator[FocusArea]:
    average = profile.results.score_pct
    for row in _known_openings(profile):
        if row.score_pct < average:
            yield FocusArea(
                name=f"the {row.name} with {row.side.capitalize()}",
                statistics=[opening_result(row)],
                training=OPENING,
                cost=(average - row.score_pct) * row.games / 100 * _weight("openings" in persona.focus),
            )


def _clock(profile: Profile, persona: Persona) -> Iterator[FocusArea]:
    clock = profile.clock
    if not clock or clock.low.errors < MIN_ERRORS or clock.low.error_pct <= clock.other.error_pct:
        return
    yield FocusArea(
        name="playing with little time on the clock",
        statistics=[
            f"With under 10% of your clock left, {clock.low.error_pct}% of your moves are errors, "
            f"compared with {clock.other.error_pct}% when you have more time."
        ],
        training=CLOCK,
        cost=(clock.low.points_lost_per_100 - clock.other.points_lost_per_100) * clock.low.moves / 100
        * _weight("time_management" in persona.focus),
    )


def _known_openings(profile: Profile) -> list[OpeningResults]:
    return [row for row in profile.by_opening if row.games >= MIN_GAMES and row.name != UNKNOWN_OPENING]


def _phase_accuracy(phase: PhaseStats) -> str:
    return f"In the {phase.phase}, your accuracy is {phase.accuracy}%."


def opening_result(row: OpeningResults) -> str:
    return f"With {row.side.capitalize()} in the {row.name}, you won {row.wins} and lost {row.losses} of {row.games} games."
