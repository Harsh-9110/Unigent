"""The browser receives exact paise as strings and ratios as decimal strings."""

from dataclasses import asdict
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Any

from src.backtest.metrics import measure, show
from src.backtest.result import Result

type Data = dict[str, Any]
MODE = "SIMULATED"


def project(r: Result) -> Data:
    sessions = [e.session.isoformat() for e in r.events if e.kind == "CLOCK"]
    curve = []
    peak = r.config.cash
    for day, b in zip(sessions, r.curve, strict=True):
        peak = max(peak, b.equity)
        with localcontext(Context(prec=38, rounding=ROUND_HALF_EVEN)):
            curve.append(
                dict(
                    day=day,
                    equity=str(b.equity),
                    drawdown=show((Decimal(b.equity) / peak - 1) * 100),
                )
            )
    metrics = dict(r.metrics or (measure([r]) if r.curve else {}))
    for key, value in metrics.items():
        if key.endswith("_paise"):
            metrics[key] = (
                {k: str(v) for k, v in value.items()} if isinstance(value, dict) else str(value)
            )

    timeline: list[Data] = []
    latest: dict[str, Data] = {}
    bars: dict[str, Data] = {}
    halts = []
    for event in r.events:
        d = event.data
        if event.kind == "MARKET" and isinstance(d["bar"], dict):
            bars[event.instrument_id] = d["bar"]
        if event.kind == "ORDER":
            row = dict(d, seq=event.seq, day=event.session.isoformat(), limit=str(d["limit"]))
            timeline.append(row)
            latest[str(d["order_id"])] = row
        if event.kind == "HALT":
            halts.append(dict(day=event.session.isoformat(), reason=d["reason"]))
    fills = [
        dict(asdict(f), price=str(f.price), fee=str(f.fee), day=sessions[f.step]) for f in r.fills
    ]
    positions = []
    if r.curve:
        last = r.curve[-1]
        for instrument, q in sorted(last.positions.items()):
            bar = bars[instrument]
            positions.append(
                dict(
                    instrument_id=instrument,
                    symbol=bar["symbol"],
                    qty=q,
                    settled=last.settled.get(instrument, 0),
                    close=str(bar["close"]),
                    value=str(q * bar["close"]),
                )
            )
    orders = sorted(latest.values(), key=lambda o: o["seq"], reverse=True)
    return dict(
        mode=MODE,
        id=r.digest,
        dataset=r.dataset,
        source=r.source,
        seed=r.seed,
        strategy=r.strategy,
        parameters=r.parameters,
        cost=r.cost_multiple,
        initial=str(r.config.cash),
        fee_model=r.fee_model,
        metrics=metrics,
        curve=curve,
        positions=positions,
        orders=orders,
        timeline=timeline[::-1],
        fills=fills[::-1],
        rejections=[o for o in orders if o["state"] == "REJECTED"],
        halts=halts,
        cash=str(r.curve[-1].cash if r.curve else r.config.cash),
    )


def summary(data: Data) -> Data:
    return {
        k: data[k]
        for k in (
            "id",
            "strategy",
            "parameters",
            "cost",
            "source",
            "seed",
            "metrics",
            "dataset",
            "mode",
        )
    }
