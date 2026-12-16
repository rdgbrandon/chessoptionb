"""Checks the numbers in a study plan against the player's statistics.

Each statistic is one finished sentence, such as "In the endgame, your accuracy
is 74.2%." A number may be cited only where the plan talks about the same
thing: 74% is not the accuracy of the middlegame, nor a share of errors, and 12
lost games are not 12 forks. Number words count too: models like to write "nine
times".
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

NUMBER = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(\s?%|\s+percent\b)?", re.IGNORECASE)

UNITS = "two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen"
TENS = "twenty thirty forty fifty sixty seventy eighty ninety"
# "One" is left out: it is rarely a number, as in "one of your pieces".
WORDS = {word: value for value, word in enumerate(UNITS.split(), start=2)}
WORDS |= {word: 10 * value for value, word in enumerate(TENS.split(), start=2)}
NUMBER_WORD = re.compile(
    rf"\b(?:({'|'.join(TENS.split())})-(one|{'|'.join(UNITS.split()[:8])})|({'|'.join(WORDS)}))\b"
    # Openings: the Four Knights Game, the Two Knights Defense, the Four Pawns Attack.
    r"(?!\s+(?:knights|pawns)\b)",
    re.IGNORECASE,
)

# "Forty percent", "from fifty to ten percent"
PERCENT_IN_WORDS = re.compile(rf"{NUMBER_WORD.pattern}(?=\s+(?:(?:to|or|and)\s+[a-z\d-]+\s+)?percent\b)", re.IGNORECASE)

# What a statistic can be about, and how a plan may put it.
SUBJECTS = {
    name: re.compile(pattern, re.IGNORECASE)
    for name, pattern in {
        "opening": r"\bopenings?\b",
        "middlegame": r"\bmiddle[ -]?games?\b",
        "endgame": r"\bend[ -]?games?\b|\bendings?\b",
        "white": r"\bwhite\b",
        "black": r"\bblack\b",
        "rapid": r"\brapid\b",
        "blitz": r"\bblitz\b",
        "bullet": r"\bbullet\b",
        "daily": r"\bdaily\b",
        "hanging": r"\bhang(?:s|ing)?\b|\bun(?:defended|protected|guarded)\b|\bbe taken\b",
        "danger": r"\bdanger\b|\bthreat|\battack(?:s|ed)?\b",
        "free piece": r"\bfree\b|\bwin a piece\b",
        "fork": r"\bfork",
        "pin": r"\bpin(?:s|ned)?\b",
        "back rank": r"\bback[- ]rank\b",
        "material": r"\bmaterial\b|\btactics?\b",
        "checkmate": r"\b(?:check)?mat(?:e|es|ed|ing)\b",
        "clock": r"\bclock\b|\btime (?:trouble|pressure|left)\b|\b(?:low on|short of|little|less) time\b",
        "rating": r"\brating\b",
    }.items()
}
# What a number can measure. A statistic that names none of these counts how often something happened.
MEASURES = {
    name: re.compile(pattern, re.IGNORECASE)
    for name, pattern in {
        "accuracy": r"\baccura",
        "won": r"\bw(?:o|i)n(?:s|ning)?\b|\bvictor",
        "drawn": r"\bdr(?:e|a)wn?s?\b",
        "lost": r"\blos(?:e|es|t|s|ses|ing)\b",
        "errors": r"\berrors?\b|\bmistakes?\b",
        "blunders": r"\bblunder",
        "rating": r"\brating\b",
    }.items()
}

# What a single number counts, if the words right beside it say so: "won 35", "12 losses".
OUTCOMES = {
    name: (
        re.compile(rf"\b(?:{verb})(?:\s+(?:only|just|about))?\s+$", re.IGNORECASE),
        re.compile(rf"\s+(?:{noun})\b", re.IGNORECASE),
    )
    for name, verb, noun in [
        ("won", r"w[io]n(?:s|ning)?", r"wins?|victor(?:y|ies)"),
        ("drawn", r"dr[ae]wn?|drawing", r"draws?"),
        ("lost", r"lost|loses?|losing", r"loss(?:es)?|defeats?"),
    ]
}
TIMES = re.compile(r"\s+times?\b", re.IGNORECASE)
GAMES = re.compile(r"\s+(?:of\b|(?:[a-z]+\s+){0,2}games?\b)", re.IGNORECASE)

# The name of an opening in a statistic. "Sicilian" is enough to mean the Sicilian Defense.
OPENING = re.compile(r"\bin the (.+?), you won\b")
OPENING_KIND = re.compile(r"\s+(?:defense|game|opening|attack|system|gambit)\b.*")

# "In your last 50 games" only says where a number comes from, so it goes with every statistic.
PERIOD = re.compile(r"\blast (\d+ (?:games|days))\b", re.IGNORECASE)

# The plan's own numbers say how much to practice: "15 minutes", "10 to 15 new puzzles", "3 times a week".
AMOUNT = r"\d+(?:\s?(?:-|–|to|or)\s?\d+)?"
PRACTICE = re.compile(
    rf"\b{AMOUNT}[\s-]+(?:(?!(?:times|games|moves|errors|blunders|of|in)\b)[a-z-]+\s+){{0,2}}"
    r"(?:minutes?|hours?|seconds?|puzzles?|problems?|exercises?|positions?|sessions?|days?|weeks?|rounds?)\b"
    rf"|\b{AMOUNT} times (?:a|per|each|every|this) (?:day|week|weekend|month|session)\b"
    rf"|\b(?:play|replay|review|analy[sz]e|study|revisit|pick|choose|go (?:over|through)|look (?:at|through))\b"
    rf"(?:\s+[a-z]+){{0,3}}\s+{AMOUNT}(?= )"
    r"|\b(?:day|week|step)s? \d+"
    r"|\b\d+\s?\+\s?\d+\b"
    # Parts of a habit, not of a schedule: "attacks 2 of yours", "the first 10 moves".
    r"|\b2 (?:of yours|(?:of your )?pieces|targets)\b|\bfirst \d+ moves\b",
    re.IGNORECASE,
)
# Progress would have to show in the statistics.
PROGRESS = re.compile(
    r"\byou(?:['’]re| are|['’]ve| have)(?: \w+)? (?:improv\w+|making (?:\w+ )?progress|getting (?:better|stronger))\b"
    r"|\balready (?:making a difference|paying off|improv\w+)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Number:
    value: float
    is_percent: bool
    # "won", "drawn", "lost", "times" or "games". None if the words beside the number do not say.
    counts: str | None


def wrong_numbers(sentence: str, statistics: list[str], earlier: str = "") -> Iterator[str]:
    """Numbers in `sentence` that no statistic about its subject contains. `earlier` is the answer up to here."""
    sentence = NUMBER_WORD.sub(_digits, sentence)
    # What a list item is about is often said only once, at its start.
    context = earlier.rpartition("\n")[2] + sentence
    subjects, measures = _named(SUBJECTS, context), _named(MEASURES, sentence)
    periods = {match[1] for statistic in statistics for match in PERIOD.finditer(statistic)}
    ignored = [match.span() for match in PRACTICE.finditer(sentence)]
    ignored += [match.span(1) for match in PERIOD.finditer(sentence) if match[1].lower() in periods]
    known = [
        number
        for statistic in statistics
        if _same_subject(statistic, subjects, context)
        and (not measures or not (measured := _named(MEASURES, statistic)) or measured & measures)
        for number in _numbers(statistic)
        # "Hanging 12 times" must not pass because of 12 lost games.
        if number.counts not in OUTCOMES or number.counts in measures
    ]
    for match in NUMBER.finditer(sentence):
        if any(start <= match.start() < end for start, end in ignored):
            continue
        cited = _number(sentence, match)
        if not any(_agree(cited, number) for number in known):
            yield match[0].strip()


def percents_in_digits(text: str) -> str:
    """Characters with a voice of their own like to write "ten percent"."""
    return PERCENT_IN_WORDS.sub(_digits, text)


def claimed_progress(text: str, statistics: list[str]) -> Iterator[str]:
    if not any("improv" in statistic for statistic in statistics):
        for match in PROGRESS.finditer(text):
            yield f"“{match[0]}”, which no number shows"


def _digits(word: re.Match[str]) -> str:
    tens, unit, single = (part and part.lower() for part in word.groups())
    return str(WORDS[single] if single else WORDS[tens] + WORDS.get(unit, 1))


def _named(patterns: dict[str, re.Pattern[str]], text: str) -> set[str]:
    return {name for name, pattern in patterns.items() if pattern.search(text)}


def _same_subject(statistic: str, subjects: set[str], context: str) -> bool:
    if opening := OPENING.search(statistic):
        if OPENING_KIND.sub("", _plain(opening[1])) not in _plain(context):
            return False
        # The English Opening is not about the opening phase.
        statistic = statistic.replace(opening[1], "")
    return _named(SUBJECTS, statistic) <= subjects


def _plain(text: str) -> str:
    """Chess.com writes "Caro Kann" and "Kings Pawn", a plan may write "Caro-Kann" and "King's Pawn"."""
    return re.sub(r"['’]", "", text.lower()).replace("-", " ")


def _numbers(statistic: str) -> Iterator[Number]:
    for match in NUMBER.finditer(statistic):
        yield _number(statistic, match)


def _number(text: str, match: re.Match[str]) -> Number:
    value, is_percent = float(match[1]), bool(match[2])
    if is_percent:
        return Number(value, True, None)
    before, after = text[: match.start()], text[match.end() :]
    for outcome, (verb, noun) in OUTCOMES.items():
        if verb.search(before) or noun.match(after):
            return Number(value, False, outcome)
    return Number(value, False, "times" if TIMES.match(after) else "games" if GAMES.match(after) else None)


def _agree(cited: Number, known: Number) -> bool:
    """A plan may round, and leave open what it counts."""
    return (
        cited.value in (known.value, int(known.value + 0.5))
        and cited.is_percent == known.is_percent
        and (cited.counts == known.counts or None in (cited.counts, known.counts))
    )
