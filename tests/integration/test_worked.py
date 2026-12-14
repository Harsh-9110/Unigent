"""Independent expected values from docs/worked_examples.md."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Literal

import pytest
from src.backtest.engine import run
from src.execution.exchange import Config, execution_price
from src.execution.orders import Fill, Order, State
from src.portfolio.ledger import Ledger
from src.strategy.interface import View

from src.data.records import Action, Bar, Market


@dataclass(frozen=True)
class Plan:
    targets: dict[int, dict[str, int]]

    def on_close(self, view: View) -> dict[str, int]:
        return self.targets.get(view.step, {})


def tape(prices: list[int], volume: int = 100) -> Market:
    bars = []
    for step, p in enumerate(prices):
        t = datetime(2025, 1, 1, 10, tzinfo=UTC) + timedelta(days=step)
        bars.append(
            Bar(t.date(), "A", "ALPHA", "EQ", t, t + timedelta(hours=1), p, p, p, p, volume)
        )
    return Market(tuple(bars), ())


def test_a_partial_expiry_and_sale() -> None:
    result = run(
        tape([1000, 1000, 1100, 1200, 1200], 13),
        Plan({0: {"A": 8}, 2: {"A": 4}}),
        Config(cash=10000, participation_bps=5000, buy_fee=1, sell_fee=2),
    )
    assert [
        (
            s.cash,
            s.sale_due,
            s.positions.get("A", 0),
            s.basis,
            s.realised,
            s.unrealised,
            s.fees,
            s.equity,
        )
        for s in result.curve
    ] == [
        (10000, 0, 0, 0, 0, 0, 0, 10000),
        (3994, 0, 6, 6000, 0, 0, 6, 9994),
        (3994, 0, 6, 6000, 0, 600, 6, 10594),
        (3990, 2400, 4, 4000, 400, 800, 10, 11190),
        (6390, 0, 4, 4000, 400, 800, 10, 11190),
    ]
    assert [s.available for s in result.curve] == [1192, 3994, 3990, 3990, 6390]
    assert [e.data["state"] for e in result.events if e.kind == "ORDER"] == [
        "NEW",
        "ACK",
        "PARTIAL",
        "CANCELLED",
        "NEW",
        "ACK",
        "FILLED",
    ]
    assert [(f.step, f.qty, f.price, f.fee) for f in result.fills] == [
        (1, 6, 1000, 6),
        (3, 2, 1200, 4),
    ]
    assert result.orders[0].cancelled == 2
    assert result.orders[0].remaining == 0


def trade(book: Ledger, oid: str, side: Literal["BUY", "SELL"], qty: int, p: int) -> Fill:
    order = Order(oid, "A", side, qty, p, 0, 1)
    book.reserve(order, 0)
    fill = Fill("F" + oid, oid, "A", side, qty, p, 0, 1)
    assert book.post(fill)
    return fill


def test_b_fifo_and_retry() -> None:
    book = Ledger(2000)
    trade(book, "1", "BUY", 3, 100)
    book.settle()
    trade(book, "2", "BUY", 2, 130)
    book.settle()
    f = trade(book, "3", "SELL", 4, 120)
    before = book.snapshot({"A": 120})
    assert (
        before.cash,
        before.sale_due,
        before.realised,
        before.unrealised,
        before.basis,
        before.equity,
    ) == (1440, 480, 50, -10, 130, 2040)
    assert not book.post(f)
    with pytest.raises(ValueError, match="conflict"):
        book.post(replace(f, price=125))
    assert book.snapshot({"A": 120}) == before
    book.settle()
    assert book.snapshot({"A": 120}).cash == 1920


def test_c_cash_competition_and_gap() -> None:
    order = Order("1", "A", "BUY", 1, 1100, 0, 1)
    with pytest.raises(ValueError, match="CASH"):
        Ledger(1100).reserve(order, 1)
    book = Ledger(1101)
    book.reserve(order, 1)
    assert book.snapshot({}).available == 0
    with pytest.raises(ValueError, match="CASH"):
        book.reserve(replace(order, order_id="2", instrument_id="B"), 1)
    gap = run(tape([1000, 1101]), Plan({0: {"A": 1}}), Config(cash=1101, buy_fee=1))
    assert not gap.fills and gap.curve[-1].available == 1101
    assert gap.orders[0].state == State.CANCELLED
    denied = run(tape([1000, 1000]), Plan({0: {"A": 1}}), Config(cash=1100, buy_fee=1))
    assert denied.orders[0].state == State.REJECTED and not denied.fills
    assert denied.orders[0].reason == "CASH"


def test_c_cannot_sell_unowned_or_unsettled_shares() -> None:
    book = Ledger(1000)
    sell = Order("s", "A", "SELL", 1, 100, 1, 2)
    with pytest.raises(ValueError, match="SHARES"):
        book.reserve(sell, 0)
    trade(book, "b", "BUY", 1, 100)
    with pytest.raises(ValueError, match="SHARES"):
        book.reserve(sell, 0)
    book.settle()
    book.reserve(sell, 0)
    with pytest.raises(ValueError, match="SHARES"):
        book.reserve(replace(sell, order_id="other"), 0)


def test_d_rounding_latency_and_zero_volume() -> None:
    cfg = Config(spread_bps=10, slippage_bps=5, delay=1)
    assert execution_price(1001, "BUY", cfg) == 1003
    assert execution_price(1001, "SELL", cfg) == 999
    plan = Plan({0: {"A": 1}})
    result = run(tape([1001] * 3), plan, cfg)
    assert [(f.step, f.price) for f in result.fills] == [(2, 1003)]
    empty = run(tape([1001] * 3, 0), plan, cfg)
    assert not empty.fills and empty.orders[0].state == State.CANCELLED


def action(kind: str, n: int = 1, cash: int = 0) -> Action:
    t = datetime(2025, 1, 1, tzinfo=UTC)
    return Action(kind, "A", kind, t.date(), t, n, 1, cash, 1000)


def test_e_dividend_and_share_events() -> None:
    book = Ledger(5000)
    trade(book, "1", "BUY", 3, 1000)
    book.settle()
    for a, p, q in [
        (action("SPLIT", 2), 500, 6),
        (action("BONUS", 1), 250, 12),
        (action("DIVIDEND", cash=10), 240, 12),
    ]:
        book.apply(a)
        s = book.snapshot({"A": p})
        assert (s.positions["A"], s.equity, s.basis, s.cash) == (q, 5000, 3000, 2000)
    assert (s.dividend_due, s.unrealised, s.available) == (120, -120, 2000)


def test_f_residual_paise_and_fractional_entitlement() -> None:
    book = Ledger(200)
    trade(book, "1", "BUY", 1, 101)
    book.settle()
    with pytest.raises(ValueError, match="fraction"):
        book.apply(replace(action("SPLIT", 3), denominator=2))
    book.apply(action("SPLIT", 3))
    trade(book, "2", "SELL", 1, 34)
    assert book.snapshot({"A": 34}).basis == 68
    trade(book, "3", "SELL", 2, 34)
    s = book.snapshot({})
    assert (s.realised, s.basis, s.equity) == (1, 0, 201)
