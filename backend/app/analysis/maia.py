"""Maia-3: predicts a human's move and, with Integrated Gradients, shows which squares the prediction rests on.

Needs the packages in requirements-maia.txt. Run `python -m app.analysis.maia` to download the model.
"""

from functools import lru_cache
from types import SimpleNamespace

import chess
import torch
from maia3.dataset import get_legal_moves_mask, tokenize_board
from maia3.model_registry import resolve_checkpoint_path, resolve_model_spec
from maia3.uci import load_model
from maia3.utils import get_all_possible_moves, mirror_move

from app.analysis.human_model import Prediction
from app.config import get_settings

# The version of each model that was tested here. Other models use the latest one.
REVISIONS = {"maia3-5m": "b6559de2398d7140b985f28fd2c19fb5e47ddabe"}

MOVES = {uci: index for index, uci in enumerate(get_all_possible_moves())}
# Integration steps. 50 are enough for nearly every position; the check below asks for more if they are not.
STEPS = (50, 200, 800)
TOLERANCE = 0.01
# More threads are no faster, and Stockfish needs the processor too.
MOST_THREADS = 4


class Maia:
    """One loaded network. Predictions are kept, because the board and the coach ask for the same ones."""

    def __init__(self, network: torch.nn.Module, history: int):
        self._network = network.requires_grad_(False)
        self._history = history
        self._cached = lru_cache(maxsize=2000)(self._predict)

    @classmethod
    def load(cls, name: str) -> "Maia":
        spec = resolve_model_spec(name)
        path = checkpoint(name, local_files_only=True)
        torch.set_num_threads(min(MOST_THREADS, torch.get_num_threads()))
        network = load_model(SimpleNamespace(**spec.config, checkpoint_path=path, device="cpu"))
        return cls(network, spec.config["history"])

    def predict(self, board: chess.Board, move: chess.Move, rating: int, opponent_rating: int) -> Prediction:
        return self._cached(board.fen(), move, rating, opponent_rating)

    def _predict(self, fen: str, move: chess.Move, rating: int, opponent_rating: int) -> Prediction:
        board = chess.Board(fen)
        tokens, ratings = self.encode(board), (rating, opponent_rating)
        logits = self.logits(torch.stack([tokens, torch.zeros_like(tokens)]), ratings)
        legal = get_legal_moves_mask(board, MOVES)
        chances = logits[0].masked_fill(~legal, -torch.inf).softmax(0)

        played = move_index(board, move)
        top_move = max(board.legal_moves, key=lambda candidate: chances[move_index(board, candidate)].item())
        weights = self.attribute(tokens, ratings, played, (logits[0, played] - logits[1, played]).item())
        return Prediction(
            rating_used=rating,
            played_prob=chances[played].item(),
            top_move=top_move,
            top_prob=chances[move_index(board, top_move)].item(),
            weights={
                square: weight
                for square, weight in zip(_squares_seen_by(board.turn), weights)
                if board.piece_at(square)
            },
        )

    def encode(self, board: chess.Board) -> torch.Tensor:
        """The network's 64 squares, seen by the side to move.

        The network takes the last 8 positions. Its own engine repeats the current one by default, and so do we:
        then every weight belongs to a piece on the board that the student is looking at.
        """
        return tokenize_board(board).repeat(1, self._history)

    def logits(self, tokens: torch.Tensor, ratings: tuple[int, int]) -> torch.Tensor:
        """The network's raw score of every move, for several inputs with the same ratings."""
        rating, opponent_rating = (torch.full((len(tokens),), float(value)) for value in ratings)
        return self._network(tokens, rating, opponent_rating)[0]

    def attribute(self, tokens: torch.Tensor, ratings: tuple[int, int], played: int, difference: float) -> list[float]:
        """Integrated Gradients from the empty board: how much each square adds to the score of the played move.

        The weights must add up to `difference`, the change in score between the empty board and this one.
        Weights that do not are not an explanation, so then every square gets none.
        """
        for steps in STEPS:
            shares = ((torch.arange(steps) + 0.5) / steps).view(-1, 1, 1)
            path = (shares * tokens).requires_grad_()
            (gradients,) = torch.autograd.grad(self.logits(path, ratings)[:, played].sum(), path)
            weights = (tokens * gradients.mean(0)).sum(1)
            if abs(weights.sum().item() - difference) <= TOLERANCE:
                return weights.tolist()
        return [0.0] * 64


def move_index(board: chess.Board, move: chess.Move) -> int:
    """The network always plays up the board, so black's moves are mirrored."""
    return MOVES[move.uci() if board.turn == chess.WHITE else mirror_move(move.uci())]


def _squares_seen_by(side: chess.Color) -> list[chess.Square]:
    """The real square behind each of the network's 64 squares."""
    return [square if side == chess.WHITE else chess.square_mirror(square) for square in chess.SQUARES]


def checkpoint(name: str, local_files_only: bool = False) -> str:
    """The path of the model file. It is downloaded during the installation, never while the app runs."""
    spec = resolve_model_spec(name)
    return resolve_checkpoint_path(spec, revision=REVISIONS.get(spec.name), local_files_only=local_files_only)


if __name__ == "__main__":
    print(checkpoint(get_settings().maia_model))
