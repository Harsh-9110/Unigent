from dataclasses import replace
from datetime import date
from pathlib import Path

from src.backtest.engine import run
from src.data.market import load
from src.data.records import Market
from src.data.synthetic import generate
from src.execution.charges import CostBook, Schedule
from src.execution.exchange import Config
from src.strategy.interface import BuyAndHold


def test_partial_fill_fees_and_cost_dependent_risk(tmp_path: Path) -> None:
    market = load(generate(42))
    bars = tuple(
        replace(b, open=100000, high=100000, low=100000, close=100000, volume=13)
        for b in market.bars[:6]
        if b.instrument_id == "LAB1"
    )
    data = Market(bars, ())
    cfg = Config(cash=1100000, participation_bps=5000, spread_bps=10, slippage_bps=5)
    profile = Schedule.read()
    free = run(data, BuyAndHold(), cfg, charges=profile, multiple=0)
    assert [(f.qty, f.price, f.fee) for f in free.fills] == [(6, 100000, 0)]
    denied = run(data, BuyAndHold(), cfg, charges=profile, multiple=1)
    assert not denied.fills and denied.orders[0].reason == "CASH"
    for scale in (1, 2):
        r = run(data, BuyAndHold(), replace(cfg, cash=2000000), charges=profile, multiple=scale)
        assert r.orders[0].cancelled == 4
        f = r.fills[0]
        assert f.price == 100000 + scale * 100
        expected = CostBook(profile, scale).charge(date(2025, 1, 2), "LAB1", "BUY", f.price * 6)
        assert f.fee == sum(expected.values()) == r.curve[-1].fees
        assert r.curve[-1].available == 2000000 - f.price * 6 - f.fee
