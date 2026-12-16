"""Checks that the coach only says what the facts contain: moves, pieces, tactics and numbers."""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

import chess

from app.coach.citations import claimed_progress, wrong_numbers

SAN = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?:[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|(?:[a-h]x)?[a-h][1-8](?:=[QRBN])?|[O0]-[O0](?:-[O0])?)[+#]?"
    r"(?![A-Za-z0-9])"
)
UCI = re.compile(r"(?<![A-Za-z0-9])[a-h][1-8]-?[a-h][1-8][qrbn]?(?![A-Za-z0-9])")
SQUARE = re.compile(r"(?<![A-Za-z0-9])[a-h][1-8](?![A-Za-z0-9])")
# Squares inside motif names such as "white_knight_on_e5_hanging".
ANY_SQUARE = re.compile(r"(?<![A-Za-z0-9])[a-h][1-8](?![A-Za-z0-9])|(?<=_)[a-h][1-8](?=_|\b)")
# "knight to f3", "bishop takes on e5": a move written out in words.
SPOKEN = re.compile(
    r"\b(king|queen|rook|bishop|knight)\s+(?:(?:from|on)\s+[a-h][1-8]\s+)?"
    r"(?:to|(?:takes|captures|taking|capturing)(?:\s+the\s+\w+)?(?:\s+on)?)\s+([a-h][1-8])\b",
    re.IGNORECASE,
)
# A bare square such as "e4" is a pawn move when the text treats it as one.
MOVE_CUE = re.compile(
    r"(?:\d+\s*\.+|\b(?:play|played|playing|plays|push|pushing|pushed|move|moves|then|after|instead))\s*$", re.IGNORECASE
)
# The "13." or "13..." in front of a move.
NUMBER_BEFORE = re.compile(r"(?<!\d)(\d{1,3})\s*(?:\.+|…)\s*$")
# "on e5", "to e5": a square, not a move.
PLACE_CUE = re.compile(r"\b(?:on|to|from|at)\s+$", re.IGNORECASE)
PIECE_LETTERS = {"king": "K", "queen": "Q", "rook": "R", "bishop": "B", "knight": "N"}

# "the white pawn on f7" or "your queen on c3": a claim about what stands where.
STANDS = re.compile(
    r"\b(?:(white(?:['’]s)?|black(?:['’]s)?|your|(?:your|the) opponent['’]s)\s+)?"
    r"(king|queen|rook|bishop|knight|pawn)\s+(?:on|at)\s+([a-h][1-8])\b",
    re.IGNORECASE,
)
# The same in facts written by code, plus where a described move ends up.
MOTIF_PIECE = re.compile(r"(white|black)_(king|queen|rook|bishop|knight|pawn)_on_([a-h][1-8])")
NAMED = re.compile(r"(White|Black)'s (king|queen|rook|bishop|knight|pawn) on ([a-h][1-8])")
DESCRIBED = re.compile(
    r"(White|Black)'s (king|queen|rook|bishop|knight|pawn) on [a-h][1-8] "
    r"(?:takes (?:White|Black)'s \w+ on|moves to) ([a-h][1-8])(?: and becomes a (queen|rook|bishop|knight))?"
)

# Words that name a tactic or grade a move, and what a motif or fact must contain to allow them.
TACTICS = [
    (re.compile(r"\bfork", re.IGNORECASE), ("_forks_", "a fork")),
    (re.compile(r"\bpin(?:s|ned|ning)?\b", re.IGNORECASE), ("_pinned_", "is pinned", "be pinned")),
    (re.compile(r"\btrapp?(?:s|ed|ing)?\b", re.IGNORECASE), ("_trapped",)),
    (re.compile(r"\bback[- ]rank", re.IGNORECASE), ("_back_rank_", "back rank")),
    (
        re.compile(r"\bhanging\b|\bundefended\b|\bunprotected\b", re.IGNORECASE),
        ("_hanging", "in danger", "can be taken", "can take it", "a piece hanging"),
    ),
    (re.compile(r"\bskewer|\bdiscovered (?:attack|check)|\bdouble check", re.IGNORECASE), ()),
    (
        # Not "check that your pieces are safe", which is advice.
        re.compile(
            r"\b(?:giv(?:es?|ing)|deliver(?:s|ing)?|with)\s+(?:an?\s+)?(?:\w+\s+)?check\b(?!mate)|\bin check\b", re.IGNORECASE
        ),
        ("giving check", "in check", "out of check", "_in_check_"),
    ),
    # Nobody moves into check, and kings are never taken.
    (re.compile(r"\binto (?:a )?check\b|\bking\b[^.,;]{0,40}\b(?:taken|captured)\b", re.IGNORECASE), ()),
    (
        re.compile(
            r"\bexpos\w+ (?:your |the |their )?(?:opponent['’]s )?king\b"
            r"|\bking(?:['’]s)? (?:\w+ )?(?:exposed|vulnerable|unsafe|open|in the open)\b",
            re.IGNORECASE,
        ),
        ("king exposed",),
    ),
    (re.compile(r"\bblunder", re.IGNORECASE), ("Blunder", "blunders per game")),
    (re.compile(r"\bbrilliant", re.IGNORECASE), ("Brilliant",)),
    (re.compile(r"\b(?:check)?mat(?:e|es|ed|ing)\b(?!rial)", re.IGNORECASE), ("_mates_in_", "checkmate", "mate_in")),
]

# Advice for every game is no claim about this one: "When an opponent blunders, take what they leave."
IN_GENERAL = re.compile(r"\b(?:when(?:ever)?|if|avoid|fewer|no more)\s+(?:[\w'’]+\s+){0,4}?blunder\w*", re.IGNORECASE)

# Claims that castling is not possible, and why. These count in a negative sentence too.
CASTLING_CLAIMS = [
    (
        re.compile(
            r"\b(?:cannot|can['’]t|could(?: not|n['’]t)) castle\b"
            r"|\bcastling[^.]* (?:is|was) (?:not (?:a )?(?:legal|allowed|possible)|illegal|impossible)\b",
            re.IGNORECASE,
        ),
        ("O is not a legal move",),
    ),
    (
        # Not "your rook has moved to c1".
        re.compile(r"\b(?:king|rook) (?:has|had) (?:already )?(?:moved|left)\b(?! (?:to|from)\b)", re.IGNORECASE),
        ("has already left", "has already moved"),
    ),
]

# Claims about what players of some level do. They need a "human_model" in the facts.
OTHER_PLAYERS = re.compile(
    r"\b(?:players?|people|opponents?)\s+(?:\w+\s+)?(?:at|of|around|on|with|from)\s+(?:\w+(?:['’]s)?\s+){0,3}(?:level|rating|strength)\b"
    r"|\b(?:at|for) (?:your|their|this|that) (?:opponent['’]s )?(?:level|rating)\b",
    re.IGNORECASE,
)
# Goes on about those players: "Their most common choice is dxe5 (66%)."
ABOUT_THEM = re.compile(r"\b(?:of|most|many|few|these|those|such|other) (?:\w+ )?(?:them|players)\b|\bcommon\b", re.IGNORECASE)
# What draws those players to a move. Only the squares of the human model may be named as the reason.
ATTRACTION = re.compile(
    r"\b(?:drawn|attracted|tempted|lured) (?:to|towards?|by|in|into)\b"
    r"|\b(?:catch(?:es|ing)?|caught|draws?|drawing|drew|attracts?|attracting) (?:\w+(?:['’]s)? ){0,3}(?:eyes?|attention)\b",
    re.IGNORECASE,
)
# The same without such a word: "86% of players would play Kg1, because they see the bishop on c4."
REASON = re.compile(r"\b(?:because|since|as they|noting|noticing|seeing|they (?:see|notice|spot))\b", re.IGNORECASE)
# "About 16% would play this, though Nf6 is more common": the 16% belong to the played move.
THE_PLAYED_MOVE = re.compile(r"\b(?:this|that|it|play(?:ed)? here)\b", re.IGNORECASE)
YOUR_LEVEL = re.compile(r"\byour (?:own )?(?:level|rating|strength)\b", re.IGNORECASE)
OPPONENTS_LEVEL = re.compile(r"\bopponent['’]s (?:level|rating|strength)\b", re.IGNORECASE)
# The human model knows nothing about this game's players: "you were drawn to the pawn" cannot be known.
MIND_READING = re.compile(
    r"\byou(?:r opponent)? (?:was|were|got|is|are|felt) (?:\w+ )?(?:drawn|attracted|tempted|lured)\b"
    r"|\b(?:caught|drew|attracted) your (?:opponent['’]s )?(?:eyes?|attention)\b",
    re.IGNORECASE,
)

PERCENTAGE = re.compile(r"(\d+(?:\.\d+)?)\s?(?:%|percent)")
# "seven percent" cannot be compared with the facts.
SPELLED_OUT = re.compile(r"\b[a-z-]+ percent\b", re.IGNORECASE)
# Whose chances a sentence talks about. In the facts, a side is always named.
CHANCES = re.compile(r"(White|Black)'s winning chances[^.%]*?(\d+)%(?: (?:to|instead of) (\d+)%)?")
OWN_CHANCES = re.compile(
    r"\byour (?:\w+ )?chances?\b|\bchances?\b.*\bfor you\b"
    r"|\b(?:gives?|giving|leaves?|leaving) you\b|\byou (?:still )?(?:have|had|keep|retain|reach|get)\b",
    re.IGNORECASE,
)
THEIR_CHANCES = re.compile(
    r"\b(?:opponent['’]s|their) (?:\w+ )?chances?\b|\bchances?\b.*\bfor (?:them|your opponent)\b"
    r"|\b(?:gives?|giving|leaves?|leaving) (?:them|your opponent)\b",
    re.IGNORECASE,
)
# The student never sees the fact sheet, so the answer must not talk about it. And the coach is not one of the players.
# A coach with a character may say "my old ship", but not "my bishop".
LEAKS = re.compile(
    r"\b(?:the|these) facts\b|\bkey points?\b|\b(?:is|are) (?:not )?listed\b|\bthe student\b|\bmine\b"
    r"|\bmy (?:own )?(?:\w+ )?(?:king|queen|rook|bishop|knight|pawn|piece|move|chance|position|opponent|side|advantage"
    r"|material|clock|time|game|rating|level|attack|defen[cs]e|plan|turn|winning|mistake|blunder|error|reply|answer"
    r"|threat|center|opening|endgame)s?\b"
    r"|\b(?:allow\w*|let\w*) me (?:to )?(?:take|capture|win|attack|fork|pin|check|play|trade)\b"
    r"|\bI (?:can |could |will |now |then |simply |just )*(?:takes?|took|captured?|won|win|attack(?:ed)?|fork(?:ed)?|threaten(?:ed)?|trade[ds]?|castled?|lost|lose)\b"
    r"|\bhuman[ _]model\b|\bplayer[ _]history\b|\bdo not (?:call|speculate)\b",
    re.IGNORECASE,
)
# Claims about the student's other games. They need a "player_history" or a summary of the student.
OTHER_GAMES = re.compile(
    r"\b(?:last|recent|earlier|previous|past|other) (?:\w+ )?games\b|\blast \d+ days\b|\b\d+ times\b"
    r"|\b(?:of|in) \d+ games\b|\b(?:pattern|habit) (?:in|of|from|across) your (?:\w+ )?games\b",
    re.IGNORECASE,
)
# The same, or a share of the student's moves in general.
WITH_NUMBERS_OF_THE_PAST = re.compile(rf"{OTHER_GAMES.pattern}|\bof your (?:\w+ )?moves\b", re.IGNORECASE)
# An accuracy of 94% does not mean that 94% of the moves were right. Only the history knows such shares.
SHARE_OF_MOVES = re.compile(r"(\d+(?:\.\d+)?)\s?% of your (?:\w+ )?moves\b", re.IGNORECASE)
# Numbers that belong to this game: "12. Nxe5", "checkmate in 2", "3 pawns".
OF_THIS_GAME = re.compile(
    r"\b\d{1,3}\s*(?:\.{1,3}|…)\s*(?=[KQRBNa-hO0])|\bmate in \d+|\b\d+ (?:pawns?|moves? later)\b", re.IGNORECASE
)
# "28. or your moves" is what is left of "28.5% of your moves". A move number is followed by a move.
BROKEN_NUMBER = re.compile(rf"(?<![\d.])\d{{1,3}}\. (?!{SAN.pattern})(?:\d|[a-z])\w*")
NEGATION = re.compile(r"\b(?:no|not|never|without|nothing|none)\b|n['’]t\b", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.!?]+[\"”')]*\s+|\n+")
MOVE_NUMBER = re.compile(r"(?:^|[\s(])\d{1,3}$")

MOVE_KEYS = {"san", "best_san", "pv_san", "moves_san"}
UCI_KEYS = {"uci"}
FEN_KEYS = {"fen", "fen_before"}
SIDE_KEYS = ("side", "side_to_move")
CHANCE_KEYS = {"win_pct", "win_pct_before", "win_pct_after"}
# Each holds a dictionary of numbers, such as {"opening": 91.2, "endgame": 88.0}.
ACCURACY_KEYS = {"approximate_accuracy", "student_accuracy_by_phase"}
# In the facts for a study plan.
STATISTIC_KEYS = {"overall", "strength", "statistics"}
# About the student's other games: finished sentences too, but next to the facts of a move or a game.
HISTORY_KEYS = {"player_history", "about_the_student"}


def normalize(san: str) -> str:
    """Ignore what players leave out: captures, checks and the kind of zero in castling."""
    return re.sub(r"[x+#]", "", san).replace("0", "O")


@dataclass
class Grounding:
    """What has been verified so far in one conversation turn."""

    student_is_white: bool = True
    moves: set[str] = field(default_factory=set)
    # Moves of the game by move number. They may be named only together with that number: "Qh5 was better" is
    # not true because Qh5 is played 20 moves later.
    game_moves: dict[int, set[str]] = field(default_factory=dict)
    uci: set[str] = field(default_factory=set)
    squares: set[str] = field(default_factory=set)
    # (color, piece, square) for everything that stands somewhere in the positions at hand.
    pieces: set[tuple[str, str, str]] = field(default_factory=set)
    # Winning chances by color.
    chances: dict[str, set[int]] = field(default_factory=lambda: {color: set() for color in chess.COLOR_NAMES})
    accuracies: set[int] = field(default_factory=set)
    # From the human model: how many players of the mover's level would play a move, and the squares that speak for it.
    human_shares: dict[str, set[int]] = field(default_factory=dict)
    human_played: set[str] = field(default_factory=set)
    human_squares: set[str] = field(default_factory=set)
    human_sides: set[str] = field(default_factory=set)
    # The numbers that belong to each key moment of the game, by its move.
    moments: dict[str, set[int]] = field(default_factory=dict)
    # Finished sentences with the numbers of a player's profile. If there are any, every number has to come from them.
    statistics: list[str] = field(default_factory=list)
    # Finished sentences about the student's other games. They prove nothing about the position on the board.
    history: list[str] = field(default_factory=list)
    text: str = ""

    def add_facts(self, facts: object, key: str = "", side: str = "") -> None:
        """Collect everything from a fact sheet or a tool result. `side` is the player the scores belong to."""
        if isinstance(facts, dict):
            side = next((facts[name] for name in SIDE_KEYS if name in facts), side)
            for name, value in facts.items():
                self.text += f" {name}"
                self.add_facts(value, key if key in ACCURACY_KEYS else name, side)
            if "win_pct_before" in facts:
                self._add_moment(facts)
            if "played_prob" in facts:
                self._add_human_model(facts)
        elif isinstance(facts, list):
            for value in facts:
                self.add_facts(value, key, side)
        elif isinstance(facts, (int, float)):
            if key in CHANCE_KEYS and side:
                self._add_chance(side, facts)
            elif key in ACCURACY_KEYS:
                self.accuracies |= _roundings(facts)
        elif isinstance(facts, str) and key in FEN_KEYS:
            self._add_position(facts)
        elif isinstance(facts, str) and key in HISTORY_KEYS:
            self.history.append(facts)
        elif isinstance(facts, str):
            if key in STATISTIC_KEYS:
                self.statistics.append(facts)
            if key in MOVE_KEYS:
                self.add_moves([facts])
            elif key in UCI_KEYS:
                self.uci.add(facts)
                self.squares |= {facts[:2], facts[2:4]}
            else:
                self.text += f" {facts}"
                # "moving the rook to d1" is as true as "Rd1".
                self.add_moves([match[0] for match in moves_in(facts)])
                self.squares |= set(ANY_SQUARE.findall(facts))
                for color, *numbers in CHANCES.findall(facts):
                    for number in filter(None, numbers):
                        self._add_chance(color.lower(), float(number))
                for pattern in (MOTIF_PIECE, NAMED):
                    for color, piece, square in pattern.findall(facts):
                        self.pieces.add((color.lower(), piece, square))
                for color, piece, square, promoted in DESCRIBED.findall(facts):
                    self.pieces.add((color.lower(), promoted or piece, square))

    def _add_chance(self, side: str, value: float) -> None:
        for color in chess.COLOR_NAMES:
            self.chances[color] |= _roundings(value if color == side else 100 - value)

    def _add_moment(self, facts: dict) -> None:
        alone = Grounding(self.student_is_white)
        alone.add_facts({key: value for key, value in facts.items() if key != "win_pct_before"})
        alone._add_chance(facts["side"], facts["win_pct_before"])
        for san in {facts["san"], facts.get("best_san", facts["san"])}:
            self.moments.setdefault(normalize(san), set()).update(*alone.chances.values())

    def _add_human_model(self, facts: dict) -> None:
        self.human_squares.update(facts["top_squares"])
        self.human_sides.add(facts["side"])
        self.human_played.add(normalize(facts["san"]))
        top = facts["top_move"]
        for san, share in ((facts["san"], facts["played_prob"]), (top["san"], top["prob"])):
            self.human_shares.setdefault(normalize(san), set()).update(_roundings(100 * share))

    def _add_position(self, fen: str) -> None:
        for square, piece in chess.Board(fen).piece_map().items():
            self.pieces.add(
                (chess.COLOR_NAMES[piece.color], chess.piece_name(piece.piece_type), chess.square_name(square))
            )

    def add_moves(self, moves: list[str]) -> None:
        for san in moves:
            self.moves.add(normalize(san))
            self.squares |= set(re.findall(r"[a-h][1-8]", san))

    def add_game_moves(self, moves: list[str]) -> None:
        for index, san in enumerate(moves):
            self.game_moves.setdefault(index // 2 + 1, set()).add(normalize(san))


@dataclass
class Check:
    """The findings for one piece of text."""

    mentioned: int = 0
    unverified_moves: list[str] = field(default_factory=list)
    # Tactics and pieces that the facts do not show.
    unverified_claims: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.unverified_moves and not self.unverified_claims

    def merge(self, other: "Check") -> None:
        self.mentioned += other.mentioned
        self.unverified_moves += other.unverified_moves
        self.unverified_claims += other.unverified_claims


def moves_in(text: str) -> Iterator[re.Match[str]]:
    """Everything in `text` that is written like a move. Squares as in "the pawn on e5" are left out."""
    return (
        match
        for match in SAN.finditer(text)
        if not (SQUARE.fullmatch(match[0]) and PLACE_CUE.search(text[: match.start()]))
    )


def move_number(text: str, move: re.Match[str]) -> int | None:
    """The move number written in front of a move."""
    number = NUMBER_BEFORE.search(text[: move.start()])
    return int(number[1]) if number else None


def check(text: str, grounding: Grounding, earlier: str = "") -> Check:
    """Find everything in `text` that the facts do not contain. `earlier` is the part of the answer before it."""
    found = Check()
    for token, verified in _mentions(text, grounding):
        found.mentioned += 1
        if not verified:
            found.unverified_moves.append(token)
    for match in STANDS.finditer(text):
        owner, piece, square = match[1], match[2].lower(), match[3].lower()
        if not any((color, piece, square) in grounding.pieces for color in _owners(owner, grounding)):
            found.unverified_claims.append(match[0])
    if grounding.statistics:
        found.unverified_claims += claimed_progress(text, grounding.statistics)
        for sentence in sentences(text):
            found.unverified_claims += wrong_numbers(sentence, grounding.statistics, earlier)
            earlier += sentence
    else:
        if grounding.history:
            found.unverified_claims += claimed_progress(text, grounding.history)
        for sentence in sentences(text):
            found.unverified_claims += _wrong_about_the_past(sentence, grounding, earlier)
            earlier += sentence
    for match in SPELLED_OUT.finditer(text):
        found.unverified_claims.append(f"“{match[0]}” instead of digits")
    for match in BROKEN_NUMBER.finditer(text):
        found.unverified_claims.append(f"the broken number “{match[0]}”")
    for match in LEAKS.finditer(text):
        found.unverified_claims.append(f"the phrase “{match[0]}”")
    for pattern, evidence in CASTLING_CLAIMS:
        for match in pattern.finditer(text):
            if not any(needle in grounding.text for needle in evidence):
                found.unverified_claims.append(match[0].lower())
    found.unverified_claims += _wrong_about_players(text, grounding)
    for sentence in sentences(text):
        if NEGATION.search(sentence):
            continue  # "It is not pinned" claims no tactic.
        claims = IN_GENERAL.sub("", sentence)
        # "You allowed a fork 10 times" is about other games, so it needs no fork on the board.
        known = grounding.text + (" ".join(grounding.history) if OTHER_GAMES.search(sentence) else "")
        for pattern, evidence in TACTICS:
            match = pattern.search(claims)
            if match and not any(needle in known for needle in evidence):
                found.unverified_claims.append(match[0].lower())
    return found


def _wrong_about_the_past(sentence: str, grounding: Grounding, earlier: str) -> Iterator[str]:
    """Numbers that neither this game nor the student's history contains, and claims about unknown other games."""
    wrong_here = [f"{number}%" for number in _wrong_numbers(sentence, grounding, earlier)]
    shares = SHARE_OF_MOVES.findall(sentence)
    if not grounding.history or not WITH_NUMBERS_OF_THE_PAST.search(sentence):
        yield from dict.fromkeys(wrong_here + [f"{number}%" for number in shares])
        if not grounding.history and (claim := OTHER_GAMES.search(sentence)):
            yield f"“{claim[0]}”, because nothing is known about other games"
        return
    for number in wrong_numbers(OF_THIS_GAME.sub("", sentence), grounding.history, earlier):
        # "Your chances drop to 24%, as in 9 of your last 50 games": the 24% are about this game.
        if not number.endswith("%") or number.replace(" ", "") in wrong_here or number.rstrip(" %") in shares:
            yield number


def _wrong_about_players(text: str, grounding: Grounding) -> Iterator[str]:
    """Claims about players of some level, and about what draws them to a move, that the human model does not make."""
    for match in MIND_READING.finditer(text):
        yield f"the phrase “{match[0]}”, which nobody can know"
    for sentence in sentences(text):
        others = list(OTHER_PLAYERS.finditer(sentence))
        if not grounding.human_shares:
            yield from (match[0] for match in others)
        for side, level in ((True, YOUR_LEVEL), (False, OPPONENTS_LEVEL)):
            color = chess.COLOR_NAMES[grounding.student_is_white == side]
            if others and grounding.human_sides and color not in grounding.human_sides and level.search(sentence):
                yield f"“{level.search(sentence)[0]}”, when the move is by the other player"
        claim = ATTRACTION.search(sentence)
        if claim and not grounding.human_squares:
            yield claim[0]
        if not claim and not (others and REASON.search(sentence)):
            continue
        # "The pawn on e5 draws them to Nxe5": a move is not a reason.
        moves = {match.span() for match in moves_in(sentence) if normalize(match[0]) in grounding.moves}
        for square in SQUARE.finditer(sentence):
            if square.span() not in moves and square[0] not in grounding.human_squares:
                yield f"{square[0]} as something that catches players’ eyes"


def _roundings(value: float) -> set[int]:
    return {int(value), round(value), int(value) + 1}


def _wrong_numbers(text: str, grounding: Grounding, earlier: str) -> Iterator[str]:
    """Percentages that are not in the facts, or that belong to the other player or to another move."""
    student, opponent = (chess.COLOR_NAMES[color] for color in (grounding.student_is_white, not grounding.student_is_white))
    for sentence in sentences(text):
        own, theirs = OWN_CHANCES.search(sentence), THEIR_CHANCES.search(sentence)
        colors = [student] if own and not theirs else [opponent] if theirs and not own else chess.COLOR_NAMES
        allowed = set().union(*(grounding.chances[color] for color in colors))
        about = _moves_named(sentence) or _moves_named(earlier)[-1:]
        if about and all(move in grounding.moments for move in about):
            allowed &= set().union(*(grounding.moments[move] for move in about))
        others = OTHER_PLAYERS.search(sentence)
        if others or ABOUT_THEM.search(sentence):
            named = {move for move in _moves_named(sentence) if move in grounding.human_shares}
            if THE_PLAYED_MOVE.search(sentence):
                named |= grounding.human_played
            shares = set().union(*(grounding.human_shares[move] for move in named or grounding.human_shares))
            allowed = shares if others and not own and not theirs else allowed | shares
        for number in PERCENTAGE.findall(sentence):
            if round(float(number)) not in allowed | grounding.accuracies:
                yield number
        earlier += sentence


def _moves_named(text: str) -> list[str]:
    return [normalize(match[0]) for match in moves_in(text)]


def _owners(owner: str | None, grounding: Grounding) -> list[str]:
    """The colors that "white", "your" or "your opponent's" can refer to."""
    if not owner:
        return chess.COLOR_NAMES
    owner = owner.lower()
    if owner.startswith(("white", "black")):
        return [owner[:5]]
    student = chess.COLOR_NAMES[grounding.student_is_white]
    return [student] if owner == "your" else [name for name in chess.COLOR_NAMES if name != student]


def _mentions(text: str, grounding: Grounding) -> Iterator[tuple[str, bool]]:
    for match in UCI.finditer(text):
        yield match[0], match[0].replace("-", "") in grounding.uci
    for match in SAN.finditer(text):
        token = match[0]
        if normalize(token) in grounding.game_moves.get(move_number(text, match), ()):
            yield token, True
        elif SQUARE.fullmatch(token) and not MOVE_CUE.search(text[: match.start()]):
            yield token, token in grounding.squares or token in grounding.moves
        else:
            yield token, normalize(token) in grounding.moves
    for match in SPOKEN.finditer(text):
        piece, square = PIECE_LETTERS[match[1].lower()], match[2].lower()
        yield match[0], any(move[0] == piece and move.endswith(square) for move in grounding.moves)


def sentences(text: str) -> list[str]:
    """Split into sentences that keep their trailing space, so that joining them restores the text."""
    parts, start = [], 0
    for match in SENTENCE_END.finditer(text):
        # The period in "12. Nxe5" or "12... e5" belongs to the move number.
        if match[0].startswith(".") and MOVE_NUMBER.search(text[start : match.start()]):
            continue
        parts.append(text[start : match.end()])
        start = match.end()
    return [*parts, text[start:]] if start < len(text) else parts
