from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from src.backtest.metrics import statistics
from src.execution.charges import CostBook, Schedule


def test_g_charge_breakdown_and_partial_fills() -> None:
    profile = Schedule.read()
    day = date(2025, 1, 6)
    b = CostBook(profile, 1)
    assert b.charge(day, "A", "BUY", 10_000_000) == dict(
        brokerage=0, stt=10000, exchange=297, ipft=10, sebi=10, stamp=1500, dp=0, gst=57
    )
    a = b.charge(day, "A", "SELL", 5_000_000)
    c = b.charge(day, "A", "SELL", 5_000_000)
    assert a["dp"] == 1300 and c["dp"] == 0
    assert sum(a.values()) + sum(c.values()) == 11908
    assert b.charge(day, "B", "SELL", 500000)["dp"] == 1300
    assert b.charge(date(2025, 1, 7), "A", "SELL", 500000)["dp"] == 1300
    for multiplier, total in enumerate((0, 11874, 23748)):
        assert (
            sum(CostBook(profile, multiplier).charge(day, "B", "BUY", 10000000).values()) == total
        )


def test_rates_and_exact_date_boundary() -> None:
    b = CostBook(Schedule.read(), 1)
    for d, exchange, ipft in [(date(2026, 2, 28), 29700, 1000), (date(2026, 3, 1), 30699, 1)]:
        fees = b.charge(d, "A", "BUY", 1_000_000_000)
        assert (fees["exchange"], fees["ipft"]) == (exchange, ipft)
    for bad in (date(2024, 9, 30), date(2027, 1, 1)):
        with pytest.raises(ValueError, match="coverage"):
            b.charge(bad, "A", "BUY", 100)
    assert b.charge(date(2025, 1, 1), "B", "BUY", 49999)["stt"] == 0
    assert b.charge(date(2025, 1, 1), "B", "BUY", 1)["stt"] == 100


def test_h_metrics_and_flat_path() -> None:
    m = statistics(100, [120, 90, 108])
    assert Decimal(m["return_pct"]) == 8 and Decimal(m["drawdown_pct"]) == 25
    assert m["net_paise"] == 8
    flat = statistics(100, [100, 100])
    assert flat["sharpe"] is None and Decimal(flat["volatility_pct"]) == 0


def test_invalid_or_incomplete_tariff_fails_closed(tmp_path: Path) -> None:
    from src.execution.charges import DEFAULT

    original = DEFAULT.read_text()
    path = tmp_path / "fees.toml"
    for before, after in [
        ("2026-03-01", "2026-02-28"),
        ("2026-03-01", "2026-03-02"),
        ("sebi = 1000", ""),
        ("https://", "http://"),
    ]:
        path.write_text(original.replace(before, after))
        with pytest.raises(ValueError):
            Schedule.read(path)
