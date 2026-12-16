"""The real network. Skipped unless the packages in requirements-maia.txt and the model are installed."""

import chess
import pytest

pytest.importorskip("maia3")
torch = pytest.importorskip("torch")

from app.analysis.maia import TOLERANCE, Maia, move_index  # noqa: E402

RATINGS = (1400, 1500)


@pytest.fixture(scope="module")
def maia() -> Maia:
    try:
        return Maia.load("maia3-5m")
    except Exception as error:
        pytest.skip(f"the model is not downloaded: {error}")


# White can take the undefended queen on d5 with the pawn on e4.
OFFER = chess.Board("rnb1kbnr/ppp1pppp/8/3q4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 3")
TAKE = chess.Move.from_uci("e4d5")


def test_players_take_a_queen_and_the_queen_is_why(maia):
    prediction = maia.predict(OFFER, TAKE, *RATINGS)

    assert prediction.top_move == TAKE and prediction.played_prob > 0.5
    assert chess.D5 in prediction.top_squares


def test_weights_belong_to_pieces_on_the_board(maia):
    weights = maia.predict(OFFER, TAKE, *RATINGS).weights
    assert set(weights) == set(OFFER.piece_map())


def test_weights_add_up_to_the_change_in_score(maia):
    """Completeness: nothing that moves the prediction is left out."""
    for move in (TAKE, chess.Move.from_uci("b1c3"), chess.Move.from_uci("a2a3")):
        tokens = maia.encode(OFFER)
        full, empty = maia.logits(torch.stack([tokens, torch.zeros_like(tokens)]), RATINGS)[:, move_index(OFFER, move)]
        weights = maia.predict(OFFER, move, *RATINGS).weights
        assert sum(weights.values()) == pytest.approx((full - empty).item(), abs=TOLERANCE)


def test_black_gets_the_same_answer_as_white_in_the_mirrored_position(maia):
    white = maia.predict(OFFER, TAKE, *RATINGS)
    black = maia.predict(OFFER.mirror(), chess.Move.from_uci("e5d4"), *RATINGS)

    assert black.played_prob == pytest.approx(white.played_prob)
    assert black.top_move == chess.Move.from_uci("e5d4")
    assert black.weights[chess.D4] == pytest.approx(white.weights[chess.D5])


def test_stronger_players_choose_differently(maia):
    move = chess.Move.from_uci("e2e4")
    weak, strong = (maia.predict(chess.Board(), move, rating, rating).played_prob for rating in (600, 2600))
    assert weak != pytest.approx(strong, abs=0.01)
