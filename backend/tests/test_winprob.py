import pytest

from app.analysis.winprob import move_accuracy, win_pct
from app.engine.stockfish import Line


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (Line(cp=0), 50),
        (Line(cp=45), 54.1),
        (Line(cp=-310), 24.2),
        (Line(cp=1000), 97.5),
        (Line(mate=3), 100),
        (Line(mate=-3), 0),
        (Line(mate=0), 0),  # already checkmated
    ],
)
def test_win_pct(line, expected):
    assert win_pct(line) == pytest.approx(expected, abs=0.1)


def test_win_pct_is_symmetric():
    assert win_pct(Line(cp=137)) + win_pct(Line(cp=-137)) == pytest.approx(100)


def test_move_accuracy_falls_from_100_to_0():
    assert move_accuracy(0) == pytest.approx(100, abs=0.01)
    assert move_accuracy(10) == pytest.approx(63.6, abs=0.1)
    assert move_accuracy(100) == 0
