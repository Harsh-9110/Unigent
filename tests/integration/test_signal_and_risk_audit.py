from datetime import timedelta
from pathlib import Path

import pytest

from src.backtest.engine import run
from src.data.market import load
from src.data.records import Market
from src.data.synthetic import generate
from src.execution.exchange import Config
from src.execution.orders import Order
from src.paper.broker import PaperBroker
from src.paper.feed import ReplayFeed
from src.portfolio.ledger import Ledger
from src.risk.gateway import Gateway, Limits
from src.strategy.interface import BuyAndHold, MovingAverage

M = load(generate(42))
FEED = ReplayFeed(M)


def test_stale_after_feed_exhausted(tmp_path: Path) -> None:
    feed = ReplayFeed(Market(M.bars[:2], ()))
    with PaperBroker(tmp_path / "p", "demo", feed, BuyAndHold(), Config()) as p:
        p.replay()
        assert p.open_orders
        p.control("tick", "year", feed[-1].at + timedelta(days=365))
        p.reconcile()
        assert (p.fresh, p.halt, len(p.open_orders)) == (False, "STALE", 0)


def test_gateway_rejects_before_observation() -> None:
    t = FEED[0].at
    g = Gateway(Limits())
    g.observe(t, t, t)
    b = Ledger(1000)
    order = Order("o", "A", "BUY", 1, 100, 0, 1)
    assert g.review(order, b, Config(), t - timedelta(days=1), None) in ("CLOCK", "STALE")


def test_benchmark_warmup() -> None:
    warm = Market(M.bars[:4], ())
    data = Market(M.bars[4:12], ())
    baseline = run(data, BuyAndHold(), Config())
    assert baseline.fills
    assert run(data, BuyAndHold(), Config(), warmup=warm).fills == baseline.fills


def test_no_buy_at_exact_average_tie_after_split() -> None:
    from fractions import Fraction

    from src.data.records import HEADERS
    from src.data.synthetic import money
    from src.execution.charges import Schedule

    prices = [30006, 30020, 30012, 29997, 30011, 30008, 29995, 29983, 30038, 10000, 10000]
    sessions = [f.bars[0].session for f in FEED[: len(prices)]]
    files = {k: [v] for k, v in HEADERS.items()}
    files["instruments.csv"].append(f"A,A,EQ,{sessions[0]},{sessions[-1]}")
    files["actions.csv"].append(f"s,A,SPLIT,{sessions[9]},{sessions[8]}T10:00:00Z,3,1,")
    d = sessions[0]
    while d <= sessions[-1]:
        times = f"15:30,{d}T11:00:00Z" if d in sessions else "CLOSED,"
        files["calendar.csv"].append(f"{d},{times}")
        d += timedelta(days=1)
    for d, p in zip(sessions, prices, strict=True):
        px = money(p)
        files["bars.csv"].append(f"{d},A,EQ,{px},{px},{px},{px},1000")
    m = load({k: "\n".join(v).encode() for k, v in files.items()})
    adjusted = [Fraction(p, 3) for p in prices[:9]] + [Fraction(prices[9])]
    assert sum(adjusted[-3:]) / 3 == sum(adjusted) / 10
    r = run(m, MovingAverage(), Config(), charges=Schedule.read())
    assert not r.fills, (r.fills, r.curve[-1])


def test_importer_fingerprint_does_not_reset_kill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib

    from src.api.lab import Lab
    from src.api.paper import Desk
    from src.data import bundle
    from src.paper.store import IntegrityError

    initial = Desk(Lab(tmp_path, None, 42))
    assert initial.apply("emergency", "kill", 0)["halt"] == "KILL"
    old = bundle.digest

    def comment_only_change(file: Path) -> str:
        if file.name == "records.py":
            return hashlib.sha256(file.read_bytes() + b"\n# comment\n").hexdigest()
        return old(file)

    monkeypatch.setattr(bundle, "digest", comment_only_change)
    try:
        reopened = Desk(Lab(tmp_path, None, 42))
    except IntegrityError:
        return
    assert initial.feed == reopened.feed
    assert reopened.state["halt"] == "KILL"


def test_ledger_does_not_admit_float_ratio() -> None:
    from dataclasses import replace

    from src.execution.orders import Fill

    initial = 2**53 + 1
    book = Ledger(initial)
    book.reserve(Order("o", "LAB1", "BUY", 1, 100, 0, 1), 0)
    book.post(Fill("f", "o", "LAB1", "BUY", 1, 100, 0, 1))
    book.settle()
    with pytest.raises(ValueError):
        book.apply(replace(M.actions[0], numerator=2.0))  # type: ignore[arg-type]
    mark = book.snapshot({"LAB1": 100})
    assert mark.equity == initial
