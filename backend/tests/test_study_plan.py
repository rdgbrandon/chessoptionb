"""The study plan: code picks what to work on, and the coach may only cite the profile's numbers."""

import re

import pytest

from app.analysis.profile import Profile, build_profile
from app.analysis.weaknesses import Weakness
from app.coach.coach import Coach, Event, Relationship
from app.coach.personas import PRESETS_BY_ID
from app.coach.providers.base import ProviderError
from app.coach.study_sheet import WEAKNESSES, focus_areas, student_rating, study_sheet
from tests.test_coach import ScriptedModel, collect, database, logged, shown  # noqa: F401
from tests.test_player_model import make_model
from tests.test_profile import move, played

HANGING = move("blunder", 0.4, weaknesses=[Weakness.HANGING_PIECE])
FORKED = move("mistake", 0.15, weaknesses=[Weakness.ALLOWED_FORK])
MISSED_MATE = move("mistake", 0.1, weaknesses=[Weakness.MISSED_MATE])
LATE = move("mistake", 0.2, "endgame", low=True)
QUIET = [move()] * 20 + [move(phase="endgame")] * 10
CARO_KANN = {"side": "black", "opening": "Caro Kann Defense Advance Variation"}


def make_profile(**changes) -> Profile:
    """Ten games: the Sicilian goes well, the Caro-Kann does not, and pieces are left hanging."""
    games = [
        *(played(number, [*QUIET, HANGING, FORKED], "win") for number in range(1, 6)),
        *(played(number, [*QUIET, HANGING, MISSED_MATE], "loss", **CARO_KANN) for number in range(6, 10)),
        played(10, QUIET, "draw", opening=None),
    ]
    return build_profile("alice", games).model_copy(update=changes)


GOOD_PLAN = [
    "You won 5, drew 1 and lost 4 of your last 10 games. ",
    "With White in the Sicilian Defense, you won 5 of 5 games.\n",
    "- You left a piece hanging 9 times in 9 games, so solve puzzles for 15 minutes on 4 days.\n",
    "Enjoy your games!",
]


def plan(model, database, profile=None) -> list[Event]:  # noqa: F811
    return collect(Coach(model, database).study_plan(profile or make_profile()))


def test_the_costliest_weakness_comes_first():
    areas = focus_areas(make_profile())

    # 9 pieces at 0.4 points, then the openings and tactics that cost less.
    assert areas[0].name == "leaving pieces hanging"
    assert areas[0].statistics == ["You left a piece hanging 9 times, in 9 of your last 10 games."]
    assert "the Caro Kann Defense with Black" in [area.name for area in areas]
    assert [area.cost for area in areas] == sorted((area.cost for area in areas), reverse=True)
    assert len(areas) == 3


def test_rare_errors_are_not_called_a_weakness():
    few = build_profile("alice", [played(number, [*QUIET, HANGING]) for number in range(1, 3)])

    assert "leaving pieces hanging" not in [area.name for area in focus_areas(few)]


def test_the_clock_is_a_topic_only_if_it_costs_something():
    def areas(*moves):
        games = [played(number, [*QUIET, *moves]) for number in range(1, 5)]
        return [area.name for area in focus_areas(build_profile("alice", games))]

    assert "playing with little time on the clock" in areas(LATE)
    assert "playing with little time on the clock" not in areas(move(low=True), HANGING)


def test_the_strength_is_the_best_opening_or_else_the_best_phase():
    assert study_sheet(make_profile())["strength"] == (
        "With White in the Sicilian Defense, you won 5 and lost 0 of 5 games."
    )
    unknown = build_profile("alice", [played(number, [*QUIET, HANGING], opening=None) for number in range(1, 6)])
    assert study_sheet(unknown)["strength"] == "In the endgame, your accuracy is 100.0%."


def test_every_number_of_the_sheet_is_in_the_profile():
    profile = make_profile()
    known = set(re.findall(r"\d+(?:\.\d+)?", profile.model_dump_json()))
    sheet = study_sheet(profile)
    statistics = [*sheet["overall"], sheet["strength"], *(text for area in sheet["focus_areas"] for text in area["statistics"])]

    for text in statistics:
        assert set(re.findall(r"\d+(?:\.\d+)?", text)) <= known, text


def test_every_weakness_has_its_own_advice():
    assert set(WEAKNESSES) == set(Weakness)


def test_the_plan_is_for_the_rating_in_the_usual_time_class():
    assert student_rating(make_profile()) == 1210


def test_a_true_plan_is_shown(database):  # noqa: F811
    model = ScriptedModel(GOOD_PLAN)

    events = plan(model, database)

    assert shown(events) == "".join(GOOD_PLAN)
    assert events[-1] == Event("done")
    [call] = logged(database)
    assert (call.kind, call.prompt_version) == ("study_plan", "STUDY_PLAN_V2")
    request = model.requests[0][-1].content
    assert "You left a piece hanging 9 times, in 9 of your last 10 games." in request


def test_a_wrong_number_is_corrected(database):  # noqa: F811
    model = ScriptedModel(["You left a piece hanging 14 times. ", "Enjoy your games!"], GOOD_PLAN)

    events = plan(model, database)

    assert shown(events) == "".join(GOOD_PLAN)
    assert "14" in model.requests[1][-1].content


def test_a_number_that_stays_wrong_is_never_shown(database):  # noqa: F811
    wrong = [GOOD_PLAN[0], "Your endgame accuracy is 12%. ", "Enjoy your games!"]

    events = plan(ScriptedModel(wrong, wrong), database)

    assert shown(events) == GOOD_PLAN[0] + "Enjoy your games!"


def test_a_plan_names_no_moves(database):  # noqa: F811
    wrong = [GOOD_PLAN[0], "Play Nf3 more often. ", "Enjoy your games!"]

    assert "Nf3" not in shown(plan(ScriptedModel(wrong, wrong), database))


def test_a_plan_is_kept_until_the_numbers_change(database):  # noqa: F811
    plan(ScriptedModel(GOOD_PLAN), database)

    assert shown(plan(ScriptedModel(), database)) == "".join(GOOD_PLAN)
    new = ScriptedModel(["A new plan for new numbers."])
    assert shown(plan(new, database, make_profile(blunders_per_game=0.2))) == "A new plan for new numbers."


def test_a_failed_plan_is_not_kept(database):  # noqa: F811
    assert plan(ScriptedModel(ProviderError("The model is not running.")), database)[-1].name == "error"
    assert shown(plan(ScriptedModel(GOOD_PLAN), database)) == "".join(GOOD_PLAN)


IMPROVED = make_model(recent_moves=[FORKED], earlier_moves=[HANGING, FORKED])


def test_changes_are_part_of_the_statistics():
    [hanging] = [area for area in focus_areas(IMPROVED.all_time, IMPROVED) if area.name == "leaving pieces hanging"]

    assert hanging.statistics[-1] == (
        "You are improving: in the last 30 days, you left a piece hanging 0 times in 12 games."
    )


def test_a_coach_raises_their_own_subject_first():
    profile = IMPROVED.all_time
    cheap_fork = move("mistake", 0.3, weaknesses=[Weakness.ALLOWED_FORK])
    profile = build_profile("alice", [played(number, [*QUIET, HANGING, cheap_fork]) for number in range(1, 11)])

    assert focus_areas(profile)[0].name == "leaving pieces hanging"
    assert "fork" in focus_areas(profile, persona=PRESETS_BY_ID["ilka"])[0].name


def test_progress_may_be_named_only_if_it_shows(database):  # noqa: F811
    praise = "You are improving: you left a piece hanging 0 times in 12 games in the last 30 days."
    model = ScriptedModel([praise], [praise], [praise])

    assert shown(plan(model, database)) == ""
    events = collect(Coach(model, database).study_plan(IMPROVED.all_time, Relationship(student=IMPROVED)))
    assert shown(events) == praise
    assert "Do not say that I am improving" in model.requests[0][-1].content
    assert "Do not say that I am improving" not in model.requests[-1][-1].content
