from datetime import UTC, datetime
from pathlib import Path

import pytest

from src.data.bundle import read_inputs
from src.data.market import load
from src.data.records import DataError, price
from src.data.signals import signal_history


def test_udiff_projection_with_additional_columns() -> None:
    files = read_inputs(Path("examples/valid"))
    expected = load(files)
    parts = files["bars.csv"].splitlines()
    files["bars.csv"] = (
        b"Extra,TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol\n"
        + b"\n".join(b"ignored," + r for r in reversed(parts[1:]))
    )
    assert load(files) == expected


def test_exact_prices() -> None:
    assert price("0.01000") == 1
    assert price("90071992547409.93") == 9007199254740993
    for bad in ["-100", "1.001", "1e-2", "0", "0.0", "1,00", "92233720368547758.08"]:
        with pytest.raises(DataError):
            price(bad)


def test_no_data_before_publication() -> None:
    m = load(read_inputs(Path("examples/valid")))
    assert signal_history(m, "LAB1", datetime(2025, 1, 3, 10, 59, tzinfo=UTC)) == {}
    with pytest.raises(DataError, match="timezone"):
        signal_history(m, "LAB1", datetime(2025, 1, 3, 12))


def test_announced_action_waits_for_effective_bar() -> None:
    m = load(read_inputs(Path("examples/valid")))
    prices = signal_history(m, "LAB1", datetime(2025, 1, 6, 10, 30, tzinfo=UTC))
    assert list(prices.values()) == [10000]


def test_jump_threshold_applied_to_adjusted_reference() -> None:
    files = read_inputs(Path("examples/valid"))
    files["bars.csv"] = files["bars.csv"].replace(b"24,25,23,24", b"24,27,23,26.40")
    assert load(files, 1000).bars[-1].close == 2640
    with pytest.raises(DataError, match="price_jump"):
        load(files, 999)
