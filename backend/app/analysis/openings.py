"""Opening theory, from lichess-org/chess-openings (CC0)."""

import csv
from functools import lru_cache

import chess

from app.config import BACKEND_DIR

OPENINGS_FILE = BACKEND_DIR / "data" / "openings.tsv"
MAX_BOOK_PLY = 20


@lru_cache
def book_positions() -> frozenset[str]:
    """EPDs of every position on the way to a named opening, so transpositions match."""
    positions = set()
    with OPENINGS_FILE.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file, delimiter="\t"):
            board = chess.Board()
            for token in row["pgn"].split():
                if not token.endswith("."):  # skip move numbers
                    board.push_san(token)
                    positions.add(board.epd())
    return frozenset(positions)


def is_book(board: chess.Board, ply: int) -> bool:
    """Whether the position reached at `ply` is known theory."""
    return ply <= MAX_BOOK_PLY and board.epd() in book_positions()
