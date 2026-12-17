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


def test_ridge_uses_executable_labels_only() -> None:
    from src.strategy.ridge import examples, predict

    # +50% on entry day is unavailable to the trade, next five bars gain 2%.
    h = (100,) * 16 + (150,) * 5 + (153,)
    assert [y for x, y in examples(h)] == [200]
    assert list(examples(h[:-1])) == []
    data = {"rise": tuple(range(300, 380)), "fall": tuple(range(380, 300, -1))}
    scores = predict(data)
    assert scores["rise"] > 0 > scores["fall"]
    assert scores == predict(dict(reversed(list(data.items()))))
    assert predict({"a": h}) == {"a": 0}


def test_optimizer_prices_covariance_and_keeps_cash() -> None:
    from src.strategy.optimize import allocate

    a = (100, 103) * 11
    b = (103, 100) * 11
    forecasts = {"a": 50, "b": 50, "z": -10}
    crowded = allocate(forecasts, {"a": a, "b": a, "z": a})
    hedged = allocate(forecasts, {"a": a, "b": b, "z": a})
    assert sum(crowded.values()) < sum(hedged.values()) <= 60
    assert hedged["z"] == 0
    assert allocate({"a": 1}, {"a": (100,) * 22}) == {"a": 30}
    weights = allocate(dict.fromkeys("abcde", 100), dict.fromkeys("abcde", (100,) * 22))
    assert sum(weights.values()) == 85 and max(weights.values()) == 30


def test_rotation_never_spends_future_sale_proceeds() -> None:
    from dataclasses import replace

    up = list(range(80, 101))
    down = list(reversed(up))
    v = replace(
        view({"A": up, "B": up, "C": down}),
        positions={"A": 10, "B": 10, "C": 200},
        available_cash=1_000_000,
    )
    strategy = Active("trend", 10_000_000)
    # 85% of INR 10,000 settled cash funds 42 shares each at INR 100.
    assert strategy.on_close(v) == {"A": 52, "B": 52, "C": 0}
    assert strategy.on_close(replace(v, available_cash=0)) == {"A": 10, "B": 10, "C": 0}
