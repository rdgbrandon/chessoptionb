"""Rewrites facts from the student's point of view before the model sees them.

"White's bishop" becomes "your bishop" or "your opponent's bishop". Left to
work this out alone, small models mix up the sides.
"""

import re

import chess

MOTIF = re.compile(r"\b(?:white|black)_[a-z0-9_]+")
OWNER = re.compile(r"\b(White|Black)'s\b")


def student_view(facts: object, student_is_white: bool, hidden: frozenset[str] = frozenset()) -> object:
    """A copy of the facts in which every text speaks to the student. `hidden` keys are left out."""
    if isinstance(facts, dict):
        return {
            key: student_view(value, student_is_white, hidden) for key, value in facts.items() if key not in hidden
        }
    if isinstance(facts, list):
        return [student_view(value, student_is_white, hidden) for value in facts]
    if isinstance(facts, str):
        return _address(MOTIF.sub(lambda match: motif_in_words(match[0]), facts), student_is_white)
    return facts


def _address(text: str, student_is_white: bool) -> str:
    student = "White" if student_is_white else "Black"
    result = OWNER.sub(lambda match: "your" if match[1] == student else "your opponent's", text)
    # A sentence that started with a side starts with a capital again.
    return re.sub(r"(^|[.] )your\b", lambda match: f"{match[1]}Your", result)


def motif_in_words(motif: str) -> str:
    """Turn "white_knight_on_e5_pinned_to_king" into "White's knight on e5 is pinned to the king"."""
    words = motif.replace("_", " ")
    for old, new in (
        ("pinned to king", "is pinned to the king"),
        ("back rank weak to", "is weak on the back rank against"),
        ("hanging", "is hanging"),
        ("trapped", "is trapped"),
        ("in check by", "is in check from"),
        ("checkmated by", "is checkmated by"),
    ):
        words = words.replace(old, new)
    words = re.sub(r"^(white|black) mates in", r"\1 checkmate in", words)
    return re.sub(
        "|".join(chess.COLOR_NAMES), lambda match: f"{match[0].capitalize()}'s", words
    )
