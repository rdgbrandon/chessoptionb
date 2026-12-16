"""The recorded games as the coach sees them, and an engine that needs no Stockfish."""

from functools import lru_cache

import chess

from app.analysis.human_model import Prediction
from app.analysis.review import game_positions
from app.coach.factsheet import AnalyzedGame
from app.db import Game
from app.engine.stockfish import LINES, Line
from tests.test_review import GAMES


@lru_cache
def analyzed(name: str) -> AnalyzedGame:
    pgn = GAMES[name]["pgn"]
    game = Game(
        id=name,
        url="",
        pgn=pgn,
        white_name="Alice",
        white_rating=594,
        white_result="checkmated",
        black_name="Bob",
        black_rating=2100,
        black_result="win",
        time_class="rapid",
        time_control="600",
        end_time=0,
        opening="Pirc Defense",
    )
    return AnalyzedGame.build(game, game_positions(pgn), [LINES.validate_python(lines) for lines in GAMES[name]["lines"]])


def ply_of(game: AnalyzedGame, move: str) -> int:
    """The ply of a move written like "17...Be6" or "11.Bg5"."""
    for ply, (before, san) in enumerate(zip(game.positions, game.moves_san), start=1):
        if f"{before.fullmove_number}{'.' if before.turn else '...'}{san}" == move:
            return ply
    raise LookupError(move)


class FakeEngines:
    """Rates every position as level and plays the first legal move."""

    def __init__(self):
        self.asked: list[str] = []

    async def analyse_position(self, board: chess.Board) -> list[Line]:
        self.asked.append(board.fen())
        return [Line(cp=0, pv=[next(iter(board.legal_moves)).uci()])]


class FakeHumanModel:
    """Expects the first legal capture, or else the first legal move, and points at the squares it is given."""

    def __init__(self, played_prob: float = 0.31, **weights: float):
        self.played_prob = played_prob
        self.weights = {chess.parse_square(square): weight for square, weight in weights.items()}
        self.asked: list[tuple[str, int, int]] = []

    def predict(self, board: chess.Board, move: chess.Move, rating: int, opponent_rating: int) -> Prediction:
        self.asked.append((board.san(move), rating, opponent_rating))
        top_move = next(board.generate_legal_captures(), None) or next(iter(board.legal_moves))
        return Prediction(rating, self.played_prob, top_move, 0.44, self.weights)
