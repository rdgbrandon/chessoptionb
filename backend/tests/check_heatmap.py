"""Do the highlighted squares really carry Maia's prediction? Run `python -m tests.check_heatmap` with Maia installed.

Takes pieces off the board and measures how far the probability of the played move falls: the strongest squares by
Integrated Gradients, the strongest by BlurIG, and random occupied ones. Good attributions beat random ones clearly.
"""

import random
from collections.abc import Callable

import chess
import torch

from app.analysis.human_model import UNUSUAL, lichess_rating
from app.analysis.maia import MOVES, Maia, get_legal_moves_mask, move_index
from app.config import get_settings
from tests.analyzed import analyzed

# Ratings as Chess.com would give them. Only white's 594 is known: the classic games are older than ratings, and the
# rapid game was recorded without its opponent's, so that one is taken to be equal.
GAMES = {"opera": (2400, 1500), "century": (2200, 2300), "rapid_594": (594, 594)}
RANDOM_SETS = 20
BLUR_STEPS, MOST_BLUR = 50, 4.0

Attribution = Callable[[Maia, torch.Tensor, tuple[int, int], int], torch.Tensor]


def integrated_gradients(maia: Maia, tokens: torch.Tensor, ratings: tuple[int, int], played: int) -> torch.Tensor:
    with torch.no_grad():
        full, empty = maia.logits(torch.stack([tokens, torch.zeros_like(tokens)]), ratings)[:, played]
    return torch.tensor(maia.attribute(tokens, ratings, played, (full - empty).item()))


def blur_integrated_gradients(maia: Maia, tokens: torch.Tensor, ratings: tuple[int, int], played: int) -> torch.Tensor:
    """The same along a path from a blurred board to the sharp one. Most positions on it cannot exist."""
    path = torch.stack([blurred(tokens, MOST_BLUR * (1 - step / BLUR_STEPS)) for step in range(BLUR_STEPS + 1)])
    middle = ((path[1:] + path[:-1]) / 2).requires_grad_()
    (gradients,) = torch.autograd.grad(maia.logits(middle, ratings)[:, played].sum(), middle)
    return (gradients * (path[1:] - path[:-1])).sum((0, 2))


def blurred(tokens: torch.Tensor, sigma: float) -> torch.Tensor:
    if sigma < 1e-3:
        return tokens
    steps = torch.arange(8.0)
    kernel = torch.exp(-((steps[:, None] - steps[None, :]) ** 2) / (2 * sigma**2)) / (sigma * (2 * torch.pi) ** 0.5)
    return torch.einsum("ar,bf,rfp->abp", kernel, kernel, tokens.view(8, 8, -1)).reshape(64, -1)


METHODS: dict[str, Attribution] = {"IG": integrated_gradients, "BlurIG": blur_integrated_gradients}


def drops(maia: Maia, board: chess.Board, move: chess.Move, ratings: tuple[int, int], count: int, spare_mover: bool):
    """The probability of the move, and how far it falls without `count` pieces, by way of choosing them."""
    tokens, played, legal = maia.encode(board), move_index(board, move), get_legal_moves_mask(board, MOVES)
    # The network sees the board from the side to move.
    origin = move.from_square if board.turn == chess.WHITE else chess.square_mirror(move.from_square)
    occupied = [square for square in range(64) if tokens[square].any() and not (spare_mover and square == origin)]
    choices = [
        sorted(occupied, key=lambda square: -weights[square])[:count]
        for weights in (method(maia, tokens, ratings, played).tolist() for method in METHODS.values())
    ]
    choices += [random.sample(occupied, count) for _ in range(RANDOM_SETS)]

    boards = tokens.repeat(len(choices) + 1, 1, 1)
    for number, squares in enumerate(choices, start=1):
        boards[number, squares] = 0
    with torch.no_grad():
        chances = maia.logits(boards, ratings).masked_fill(~legal, -torch.inf).softmax(1)[:, played]
    fall = (chances[0] - chances[1:]).tolist()
    by_method = dict(zip(METHODS, fall)) | {"random": sum(fall[len(METHODS) :]) / RANDOM_SETS}
    return chances[0].item(), by_method


def main() -> None:
    random.seed(1)
    maia = Maia.load(get_settings().maia_model)
    for count, spare_mover in ((3, False), (3, True), (1, False), (1, True)):
        print(f"\n{count} piece(s) removed{', never the one that moves' if spare_mover else ''}: fall in percentage points")
        everything = []
        for name, (white, black) in GAMES.items():
            game, rows = analyzed(name), []
            for before, after in zip(game.positions, game.positions[1:]):
                if before.legal_moves.count() == 1:
                    continue
                ratings = [lichess_rating(rating, "rapid") for rating in (white, black)]
                ratings = tuple(ratings if before.turn == chess.WHITE else reversed(ratings))
                chance, fall = drops(maia, before, after.peek(), ratings, count, spare_mover)
                if chance >= UNUSUAL:  # The app highlights nothing for unusual moves.
                    rows.append(fall)
            report(name, rows)
            everything += rows
        report("all", everything)


def report(name: str, rows: list[dict[str, float]]) -> None:
    means = "  ".join(f"{way} {100 * sum(row[way] for row in rows) / len(rows):5.1f}" for way in rows[0])
    better = "  ".join(f"{way} {sum(row[way] > row['random'] for row in rows) / len(rows):.0%}" for way in METHODS)
    print(f"  {name:10} {len(rows):3} moves   {means}   better than random: {better}")


if __name__ == "__main__":
    main()
