"""Release 1, 2, 3 and 6. Independent oracles use no production matching or basis code."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from hypothesis import given, settings
from hypothesis import strategies as st

from src.backtest.engine import run
from src.data.market import load
from src.data.records import Bar, Market
from src.data.synthetic import generate
from src.execution.exchange import Config
from src.strategy.interface import MovingAverage, View


@settings(max_examples=12, deadline=None)
@given(st.integers(0, 99999), st.integers(8, 45))
def test_release_1_change_and_delete_future(seed: int, n: int) -> None:
    market = load(generate(seed))
    cutoff = market.bars[2 * n - 1].session
    short = Market(market.bars[: 2 * n], tuple(a for a in market.actions if a.ex_date <= cutoff))
    altered = Market(
        short.bars
        + tuple(
            replace(b, open=101, high=101, low=101, close=101, volume=0)
            for b in market.bars[2 * n :]
        ),
        short.actions,
    )

    def prefix(m: Market) -> list[object]:
        result = run(m, MovingAverage(fast=2, slow=4, shares=5), Config())
        return [e for e in result.events if e.session <= cutoff]

    expected = prefix(short)
    assert expected == prefix(market) == prefix(altered)


@dataclass(frozen=True)
class Schedule:
    targets: tuple[int, ...]

    def on_close(self, v: View) -> dict[str, int]:
        return {"A": self.targets[v.step]}


@settings(max_examples=80, deadline=None)
@given(
    st.lists(
        st.tuples(st.integers(90, 110), st.integers(0, 16), st.integers(0, 25)),
        min_size=4,
        max_size=32,
    )
)
def test_release_2_and_3_random_orders(rows: list[tuple[int, int, int]]) -> None:
    bars = []
    for j, (p, volume, _) in enumerate(rows):
        at = datetime(2025, 2, 1, 10, tzinfo=UTC) + timedelta(days=j)
        bars.append(Bar(at.date(), "A", "A", "EQ", at, at, p, p, p, p, volume))
    # All prices stay inside the 30% collar. The oracle stores one cost per share.
    cfg = Config(cash=1500, participation_bps=5000, protection_bps=3000, buy_fee=1, sell_fee=2)
    result = run(Market(tuple(bars), ()), Schedule(tuple(r[2] for r in rows)), cfg)
    cash = 1500
    due = fees = realised = pending = 0
    units: list[int] = []
    expected = []
    for step, (price, volume, target) in enumerate(rows):
        cash += due
        due = 0
        qty = min(abs(pending), volume // 2)
        if qty:
            expected.append((step, "BUY" if pending > 0 else "SELL", qty, price))
        if pending > 0:
            cash -= qty * (price + 1)
            fees += qty
            units.extend([price] * qty)
        elif pending < 0:
            assert qty <= len(units)
            due = qty * price
            realised += due - sum(units[:qty])
            del units[:qty]
            fees += 2 * qty
            cash -= 2 * qty
        settled = len(units) - (qty if pending > 0 else 0)
        pending = target - len(units)
        ceiling = price * 130 // 100
        hold = pending * (ceiling + 1) if pending > 0 else -pending * 2
        if hold > cash or -pending > settled:
            pending = hold = 0
        s = result.curve[step]
        assert s.available == cash - hold >= 0
        assert s.positions.get("A", 0) == len(units)
        assert (s.cash, s.sale_due, s.fees, s.basis) == (cash, due, fees, sum(units))
        assert (s.realised, s.unrealised) == (realised, len(units) * price - sum(units))
        assert s.equity == cash + due + len(units) * price == 1500 + realised + s.unrealised - fees
    assert [(f.step, f.side, f.qty, f.price) for f in result.fills] == expected
    orders = {o.order_id: o for o in result.orders}
    for f in result.fills:
        o = orders[f.order_id]
        assert o.submitted < f.step == o.eligible


def test_release_6_byte_identical_outputs_and_ties() -> None:
    m = load(generate(11))
    a = run(m, MovingAverage(), Config())
    b = run(m, MovingAverage(), Config())
    c = run(Market(tuple(reversed(m.bars)), tuple(reversed(m.actions))), MovingAverage(), Config())
    assert a.fills
    assert a.encode() == b.encode() == c.encode()
    assert a.digest == b.digest == c.digest == sha256(a.encode()).hexdigest()
    assert a.digest != run(m, MovingAverage(), Config(delay=1)).digest
