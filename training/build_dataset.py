"""Step 1: collect games, analyze them and choose the moves to learn from.

    python training/build_dataset.py --games 700 --examples 2600

The games come from the Lichess open database (CC0), read only as far as needed.
Their players' names are not kept.
"""

import argparse
import asyncio
import io
import random
import re
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence

import chess
import chess.pgn
import httpx
from common import DATA, EXAMPLES, GAMES, Example, Games, NoModel, Split, explain_task, settings, write_jsonl
from sqlmodel import Session, select

from app.analysis.classify import Classification
from app.analysis.motifs import find_motifs
from app.analysis.words import purposes
from app.coach import prompts
from app.coach.coach import Coach
from app.coach.factsheet import AnalyzedGame
from app.coach.personas import DEFAULT_ID, PRESETS_BY_ID
from app.coach.student_view import student_view
from app.db import Game, create_database
from app.engine.stockfish import EnginePool, EngineUnavailable

DUMP = "https://database.lichess.org/standard/lichess_db_standard_rated_{month}.pgn.zst"

# Ratings from 800 to 2200, with the same number of games for every 200 points.
LOWEST, HIGHEST, BAND = 800, 2200, 200
MIN_PLIES, MAX_PLIES = 40, 160

# Mostly errors and strong moves: a coach has little to say about the others.
SHARES = {
    Classification.BLUNDER: 0.16,
    Classification.MISTAKE: 0.16,
    Classification.MISS: 0.12,
    Classification.INACCURACY: 0.16,
    Classification.GREAT: 0.11,
    Classification.BRILLIANT: 0.05,
    Classification.BEST: 0.08,
    Classification.EXCELLENT: 0.06,
    Classification.GOOD: 0.06,
    Classification.BOOK: 0.04,
}
MAX_PER_GAME = 6
# In the app, people ask about their own moves more often than about the opponent's.
OWN_MOVES = 0.8
# The rest is written by the other coaches, so that the model does not forget how to play a character.
DEFAULT_COACH = 0.75
# One of these for every so many explanations.
EXPLANATIONS_PER_INTENT = 6
HELD_OUT = {"test": 0.08, "val": 0.04}

Move = tuple[str, int]

# What a purpose from `words.purposes` starts with, and the intent it stands for. The first match wins.
INTENTS = [
    ("gets out of check", "escape check"),
    ("captures", "take back"),
    ("moves", "save a piece"),
    ("protects", "defend"),
    ("attacks", "attack"),
    ("offers a trade", "trade"),
    ("brings", "king safety"),
    ("develops", "develop"),
    ("places", "control the center"),
]


def lichess_games(month: str) -> Iterator[chess.pgn.Game]:
    """The rated games of a month, read from the web one by one."""
    import zstandard

    with httpx.stream("GET", DUMP.format(month=month), timeout=60) as response:
        response.raise_for_status()
        reader = zstandard.ZstdDecompressor().stream_reader(_Chunks(response.iter_bytes()))
        text = io.TextIOWrapper(reader, encoding="utf-8")
        while game := chess.pgn.read_game(text):
            yield game


class _Chunks(io.RawIOBase):
    """Makes a file out of the pieces of a download."""

    def __init__(self, chunks: Iterator[bytes]):
        self._chunks, self._rest = chunks, b""

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: memoryview) -> int:
        while not self._rest:
            try:
                self._rest = next(self._chunks)
            except StopIteration:
                return 0
        count = min(len(buffer), len(self._rest))
        buffer[:count], self._rest = self._rest[:count], self._rest[count:]
        return count


def to_game(pgn: chess.pgn.Game) -> Game | None:
    """The game as the app stores it, without names. None for games that teach little."""
    tags = pgn.headers
    speed = re.search(r"\b(Blitz|Rapid|Classical)\b", tags.get("Event", ""))
    ratings = [tags.get(tag, "") for tag in ("WhiteElo", "BlackElo")]
    if not speed or not all(rating.isdigit() for rating in ratings):
        return None
    if not all(LOWEST <= int(rating) < HIGHEST for rating in ratings):
        return None
    plies = sum(1 for _ in pgn.mainline_moves())
    if not MIN_PLIES <= plies <= MAX_PLIES or tags.get("Termination") not in ("Normal", "Time forfeit"):
        return None
    lost = "timeout" if tags["Termination"] == "Time forfeit" else "resigned"
    if pgn.end().board().is_checkmate():
        lost = "checkmated"
    results = {"1-0": ("win", lost), "0-1": (lost, "win")}.get(tags.get("Result"), ("agreed", "agreed"))
    url = tags.get("Site", "")
    for tag in ("White", "Black"):
        tags[tag] = "?"
    return Game(
        id=f"lichess-{url.rsplit('/', 1)[-1]}",
        url=url,
        pgn=str(pgn),
        white_name="?",
        black_name="?",
        white_rating=int(ratings[0]),
        black_rating=int(ratings[1]),
        white_result=results[0],
        black_result=results[1],
        time_class="rapid" if speed[1] == "Classical" else speed[1].lower(),
        time_control=tags.get("TimeControl", "-"),
        end_time=0,
        opening=tags.get("Opening"),
    )


def collect(games: Iterable[chess.pgn.Game], wanted: int) -> Iterator[Game]:
    """The first `wanted` usable games, spread evenly over the ratings."""
    bands = (HIGHEST - LOWEST) // BAND
    limit = -(-wanted // bands)
    found: Counter[int] = Counter()
    for pgn in games:
        if not (game := to_game(pgn)):
            continue
        band = ((game.white_rating + game.black_rating) // 2 - LOWEST) // BAND
        if found[band] < limit:
            found[band] += 1
            yield game
            if found.total() >= wanted or all(found[band] >= limit for band in range(bands)):
                return


def choose(moves: dict[Classification, list[Move]], wanted: int, rng: random.Random) -> list[Move]:
    """Moves in the proportions of SHARES, with a limit per game. Rare classes may stay below their share."""
    per_game: Counter[str] = Counter()
    chosen: list[Move] = []
    # The rarest first: the others find enough moves in what is left.
    for classification in sorted(SHARES, key=lambda name: len(moves.get(name, ()))):
        candidates = list(moves.get(classification, ()))
        rng.shuffle(candidates)
        left = round(SHARES[classification] * wanted)
        for game_id, ply in candidates:
            if not left:
                break
            if per_game[game_id] < MAX_PER_GAME:
                per_game[game_id] += 1
                left -= 1
                chosen.append((game_id, ply))
    return chosen


def split_of(game_id: str) -> Split:
    """Whole games are held out, because neighboring positions of one game are almost the same."""
    place = random.Random(game_id).random()
    for split, share in HELD_OUT.items():
        if place < share:
            return split
        place -= share
    return "train"


def intent_of(found: Sequence[str]) -> tuple[str, str] | None:
    """A short label and the purpose it stands for, from what the move does on the board. None if that shows nothing."""
    for start, label in INTENTS:
        for purpose in found:
            if purpose.startswith(start):
                return label, purpose
    return None


def intent_example(game: AnalyzedGame, ply: int, student_is_white: bool) -> Example | None:
    """Task B: read the position and the list of motifs, and name the most likely intent."""
    before, after = game.positions[ply - 1 : ply + 1]
    move = after.peek()
    if not (intent := intent_of(purposes(before, move))):
        return None
    san = before.san(move)
    facts = student_view(
        {"fen_before": before.fen(), "played": san, "motifs_after_move": find_motifs(after)}, student_is_white, frozenset()
    )
    label, purpose = student_view(list(intent), student_is_white, frozenset())
    return Example(
        id=f"{game.game.id}-{ply}-intent",
        split=split_of(game.game.id),
        task="intent",
        game_id=game.game.id,
        ply=ply,
        student_is_white=student_is_white,
        coach=DEFAULT_ID,
        classification=game.review.moves[ply - 1].classification,
        prompt_version="INTENT_LABEL_V1",
        messages=[{"role": "user", "content": prompts.intent_label(facts)}],
        answer=f"{label.capitalize()}: {san} {purpose}. That was probably the idea.",
    )


async def main(arguments: argparse.Namespace) -> None:
    rng = random.Random(arguments.seed)
    DATA.mkdir(parents=True, exist_ok=True)
    database = create_database(GAMES)
    with Session(database) as session:
        missing = arguments.games - len(session.exec(select(Game.id)).all())
        if missing > 0:
            print(f"Reading {missing} games from Lichess", flush=True)
            for game in collect(lichess_games(arguments.month), missing):
                session.merge(game)
            session.commit()
        game_ids = list(session.exec(select(Game.id).order_by(Game.id)))

    engines = EnginePool(settings(engine_pool_size=arguments.engines), database)
    games = Games(database, engines)
    moves: dict[Classification, list[Move]] = defaultdict(list)
    started = time.monotonic()
    try:
        for number, game_id in enumerate(game_ids, start=1):
            game = await games.load(game_id)
            for move in game.review.moves:
                moves[move.classification].append((game_id, move.ply))
            if number % 25 == 0:
                print(f"Analyzed {number} of {len(game_ids)} games in {time.monotonic() - started:.0f} s", flush=True)

        coach = Coach(NoModel(), database)
        others = [name for name in PRESETS_BY_ID if name != DEFAULT_ID]
        examples = []
        for number, (game_id, ply) in enumerate(sorted(choose(moves, arguments.examples, rng))):
            game = await games.load(game_id)
            student_is_white = (ply % 2 == 1) == (rng.random() < OWN_MOVES)
            persona = DEFAULT_ID if rng.random() < DEFAULT_COACH else rng.choice(others)
            task = await explain_task(coach, games, game_id, ply, student_is_white, persona)
            examples.append(
                Example(
                    id=f"{game_id}-{ply}-{persona}",
                    split=split_of(game_id),
                    task="explain",
                    game_id=game_id,
                    ply=ply,
                    student_is_white=student_is_white,
                    coach=persona,
                    classification=game.review.moves[ply - 1].classification,
                    prompt_version=task.prompt_version,
                    messages=[{"role": message.role, "content": message.content} for message in task.messages],
                )
            )
            if number % EXPLANATIONS_PER_INTENT == 0 and (example := intent_example(game, ply, student_is_white)):
                examples.append(example)
    except EngineUnavailable as error:
        raise SystemExit(str(error)) from error
    finally:
        await engines.close()
    write_jsonl(EXAMPLES, examples)
    print(f"{len(examples)} examples in {EXAMPLES}")
    for name in ("task", "split", "classification", "coach"):
        print(f"  {name}: {dict(Counter(getattr(example, name) for example in examples).most_common())}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--games", type=int, default=700)
    parser.add_argument("--examples", type=int, default=2600, help="explanations; the intent examples come on top")
    parser.add_argument("--engines", type=int, default=4, help="Stockfish processes at once")
    parser.add_argument("--month", default="2026-11", help="which Lichess dump to read")
    parser.add_argument("--seed", type=int, default=1)
    asyncio.run(main(parser.parse_args()))
