"""Numbers in a study plan: each one belongs to one statistic and what it is about."""

import pytest

from app.coach.citations import claimed_progress, percents_in_digits, wrong_numbers

STATISTICS = [
    "You won 35, drew 3 and lost 12 of your last 50 games.",
    "Your average accuracy is 89.5%.",
    "You make 1.4 blunders per game.",
    "In the endgame, your accuracy is 91.8%.",
    "In the middlegame, your accuracy is 86.4%.",
    "In the middlegame, 24.8% of your moves are errors.",
    "You left a piece hanging 9 times, in 8 of your last 50 games.",
    "You allowed a fork 11 times, in 7 of your last 50 games.",
    "With Black in the Sicilian Defense, you won 2 and lost 6 of 9 games.",
    "With White in the Caro Kann Defense, you won 5 and lost 2 of 7 games.",
    "With White in the English Opening, you won 1 and lost 4 of 5 games.",
    "With under 10% of your clock left, 31% of your moves are errors, compared with 14% when you have more time.",
]


def wrong(sentence: str, earlier: str = "") -> list[str]:
    return list(wrong_numbers(sentence, STATISTICS, earlier))


@pytest.mark.parametrize(
    "sentence",
    [
        "You won 35 of your last 50 games.",
        "Your endgame is strong, with an accuracy of 91.8%.",
        "Your endgame is strong, with an accuracy of 92%.",
        "In the middlegame, 24.8% of your moves are mistakes, so slow down there.",
        "You left pieces unprotected 9 times in 8 games.",
        "You left a piece hanging nine times in eight of your last fifty games.",
        "As Black you lost 6 of 9 games in the Sicilian Defense.",
        "When you are low on time, 31% of your moves are errors instead of 14%.",
        "You make 1.4 blunders per game.",
        "Your record is solid, with 35 wins, 3 draws and 12 losses.",
        "With White, the Caro-Kann brought you 5 wins and only 2 losses.",
        "You won just 1 of 5 games in the English with White.",
        "The Four Knights Game and the Two Knights Defense are good choices.",
        # The plan's own numbers.
        "Solve mixed tactics puzzles for 20 minutes on 3 days.",
        "Solve 10 to 15 new puzzles about forks, 3 times a week.",
        "Spend twenty-five minutes on Day 1 and play two slow games on the weekend.",
        "Review 4 of your lost games and play a 15+10 game.",
        "Look for a square from which an enemy piece could attack two of yours.",
    ],
)
def test_true_numbers_pass(sentence):
    assert wrong(sentence) == []


@pytest.mark.parametrize(
    ("sentence", "number"),
    [
        ("Your endgame accuracy is 86.4%.", "86.4%"),  # That is the middlegame.
        ("Your accuracy is 91.8%.", "91.8%"),  # Only in the endgame.
        ("In the middlegame, your accuracy is 24.8%.", "24.8%"),  # That is the share of errors.
        ("You left a piece hanging 11 times.", "11"),  # Those are the forks.
        ("You left a piece hanging twelve times.", "12"),
        ("You left a piece hanging 8 times.", "8"),  # In 8 games, but 9 times.
        ("You lost 35 of your last 50 games.", "35"),
        ("You had 12 wins in your last 50 games.", "12"),
        ("With White in the Caro-Kann, you won 1 of 7 games.", "1"),  # That is the English Opening.
        ("You won 2 of 9 games with Black.", "2"),  # Only in the Sicilian Defense.
        ("You blunder 3 times per game.", "3"),
        ("Your rating will rise by 100 points.", "100"),
    ],
)
def test_numbers_of_something_else_are_found(sentence, number):
    assert number in wrong(sentence)


def test_a_list_item_names_its_subject_once():
    item = "- Work on the middlegame. "
    assert wrong("Your accuracy there is 86.4%.", earlier=f"You do well.\n{item}") == []
    assert wrong("Your accuracy there is 86.4%.", earlier=f"{item}\n- Next, the endgame. ") == ["86.4%"]


def test_progress_needs_a_number():
    assert list(claimed_progress("Keep going, you're already improving!", STATISTICS))
    assert list(claimed_progress("You are making great progress.", STATISTICS))
    assert list(claimed_progress("Your focus is already making a difference.", STATISTICS))
    assert not list(claimed_progress("Keep going, and you will improve.", STATISTICS))


def test_the_period_goes_with_every_statistic():
    assert wrong("In your last 50 games, 24.8% of your moves in the middlegame are errors.") == []
    assert wrong("In your last 60 games, 24.8% of your moves in the middlegame are errors.") == ["60"]


@pytest.mark.parametrize(
    ("text", "digits"),
    [
        ("only ten percent", "only 10 percent"),
        ("from fifty to twenty-three percent", "from 50 to 23 percent"),
        ("two pawns and forty percent", "two pawns and 40 percent"),
        ("the Four Knights", "the Four Knights"),
    ],
)
def test_percentages_in_words_become_digits(text, digits):
    assert percents_in_digits(text) == digits
