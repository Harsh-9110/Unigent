from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from src.strategy.active import Active
from src.strategy.interface import View


def view(series: dict[str, list[int]], step: int = 0) -> View:
    return View(
        step,
        date(2025, 1, 1),
        datetime(2025, 1, 1, tzinfo=UTC),
        {k: tuple(map(Decimal, v)) for k, v in series.items()},
        {k: v[-1] * 100 for k, v in series.items()},
        {},
        10_000_000,
    )


def test_ranking_ties_and_cash_buffer() -> None:
    prices = list(range(80, 101))
    v = view(dict.fromkeys("EDCBA", prices))
    assert Active("trend", v.available_cash).on_close(v) == dict(A=300, B=300, C=250, D=0, E=0)
    assert Active("trend", v.available_cash).on_close(view({"A": prices}, 1)) == {}
    with pytest.raises(ValueError):
        Active("unknown", 1)


def test_breakout_pullback_and_exit() -> None:
    v = view(
        {
            "A": list(range(80, 101)),
            "B": [80] * 15 + [100] * 5 + [96],
            "C": list(range(120, 99, -1)),
        }
    )
    breakout = Active("breakout", v.available_cash).on_close(v)
    assert breakout == {"A": 300, "B": 0, "C": 0}
    pullback = Active("pullback", v.available_cash).on_close(v)
    assert pullback == {"A": 0, "B": 312, "C": 0}
    assert Active("trend", 1).on_close(view({"A": [99, 100]})) == {"A": 0}
