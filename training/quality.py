"""Judges the wording of an explanation by rules: which tactics it names, and whether it fits the label of the move.

Shared by the dataset check and the evaluation.
"""

import re

from app.analysis.classify import ERRORS, Classification
from app.coach.validator import IN_GENERAL, NEGATION, sentences

# What an explanation may call a tactic, and the words that the facts use for it.
TACTICS = {
    "fork": (r"\bfork|\battack\w* (?:both|two)\b", r"\bfork"),
    "pin": (r"\bpin(?:s|ned|ning)?\b", r"\bpinned\b"),
    "trapped piece": (r"\btrapp?(?:s|ed|ing)\b", r"\btrapped\b"),
    "back rank": (r"\bback[- ]rank", r"\bback rank"),
    "hanging piece": (
        r"\bhanging\b|\bundefended\b|\bunprotected\b|\bin danger\b|\bcan (?:simply |just |easily |now |then )?"
        r"(?:be taken|be captured|take|capture|grab|win)\b|\bfor free\b",
        r"\bin danger\b|\bcan be taken\b|\bis hanging\b|\bis left to be taken\b",
    ),
    "checkmate": (r"\b(?:check)?mat(?:e|es|ed|ing)\b", r"\bcheckmate"),
}
PRAISE = re.compile(
    r"\b(?:great|excellent|brilliant|perfect|superb|wonderful|fantastic|strong|good|best|ideal|smart|clever) "
    r"(?:move|choice|decision|idea|find|play)\b|\bwell (?:played|done)\b",
    re.IGNORECASE,
)
BLAME = re.compile(r"\b(?:mistake|blunder\w*|inaccura\w+|error|bad move|poor (?:move|choice)|weak move|wrong)\b", re.IGNORECASE)
# Praise that is about another move, or that is taken back.
TURNED = re.compile(
    r"\bbest (?:play|reply|choice for (?:them|your opponent))\b|"
    r"\b(?:better|would have|instead|but|however|although|though|looks?|seems?|could have|next time|always|usually)\b"
    r"|\bengine['’]s|\b(?:good|best|great|strong) (?:move|idea|choice|play) (?:is|was|for|needs|must|should|can)\b",
    re.IGNORECASE,
)


def tactics_in_facts(key_points: list[str]) -> set[str]:
    text = " ".join(key_points)
    return {name for name, (_, evidence) in TACTICS.items() if re.search(evidence, text, re.IGNORECASE)}


def tactics_named(text: str) -> set[str]:
    claims = " ".join(sentence for sentence in sentences(text) if not NEGATION.search(sentence))
    return {name for name, (pattern, _) in TACTICS.items() if re.search(pattern, claims, re.IGNORECASE)}


def contradicts(text: str, classification: Classification, played: str, best: str | None) -> str | None:
    """The sentence that praises an error or blames a move that is none."""
    # The last sentence is a principle for other games.
    for sentence in sentences(text)[:-1]:
        claims = IN_GENERAL.sub("", sentence)
        if NEGATION.search(claims):
            continue
        if classification in ERRORS:
            if PRAISE.search(claims) and not TURNED.search(claims) and not (best and best in claims):
                return sentence.strip()
        elif BLAME.search(claims) and (played in claims or re.search(r"\b(?:this|your) move\b", claims, re.IGNORECASE)):
            return sentence.strip()
    return None
