"""Daily total-account metrics. Decimal strings are used for ratios in JSON."""

from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from typing import Any

from src.backtest.result import Result
from src.execution.orders import State

D = Decimal
ZERO = D(0)


def show(x: Decimal) -> str:
    return format(x, ".8f")


def statistics(
    start: int, ends: list[int], annual: int = 252, rf: Decimal = ZERO
) -> dict[str, Any]:
    if not ends or any(type(n) is not int or n <= 0 for n in (start, annual, *ends)) or rf <= -1:
        raise ValueError("require positive equity, observations and annualisation")
    with localcontext(Context(prec=38, rounding=ROUND_HALF_EVEN)):
        returns = []
        prev = peak = start
        dd = D(0)
        for n in ends:
            returns.append(D(n) / prev - 1)
            peak = max(peak, n)
            dd = max(dd, 1 - D(n) / peak)
            prev = n
        count = len(ends)
        growth = D(prev) / start
        vol = sharpe = None
        if count > 1:
            mean = sum(returns, D(0)) / count
            sd = (sum(((r - mean) ** 2 for r in returns), D(0)) / (count - 1)).sqrt()
            vol = show(sd * D(annual).sqrt() * 100)
            if sd:
                daily = (1 + rf) ** (D(1) / annual) - 1
                sharpe = show((mean - daily) * D(annual).sqrt() / sd)
        return {
            "net_paise": prev - start,
            "sessions": count,
            "return_pct": show((growth - 1) * 100),
            "annualized_pct": show((growth ** (D(annual) / count) - 1) * 100),
            "volatility_pct": vol,
            "sharpe": sharpe,
            "drawdown_pct": show(dd * 100),
            "annual_sessions": annual,
            "risk_free_annual": str(rf),
            "short_sample": count < annual,
            "sharpe_note": None
            if sharpe is not None
            else ("insufficient observations" if count < 2 else "zero variance"),
        }


def measure(runs: list[Result]) -> dict[str, Any]:
    """Stitch independent folds by adding their daily P&L to one starting balance."""
    if not runs:
        raise ValueError("empty evaluation")
    start = runs[0].config.cash
    path: list[int] = []
    charges: dict[str, int] = {}
    fees = gross = friction = trades = fills = partials = rejects = cancelled = opened = 0
    for r in runs:
        if r.config.cash != start:
            raise ValueError("different initial capital")
        offset = path[-1] - start if path else 0
        path.extend(b.equity + offset for b in r.curve)
        fees += r.curve[-1].fees
        fills += len(r.fills)
        trades += len({f.order_id for f in r.fills})
        gross += sum(f.qty * f.price for f in r.fills)
        partials += sum(0 < o.filled < o.qty for o in r.orders)
        rejects += sum(o.state == State.REJECTED for o in r.orders)
        cancelled += sum(o.cancelled for o in r.orders)
        opened += sum(o.remaining > 0 for o in r.orders)
        for e in r.events:
            if e.kind == "CHARGES":
                components = e.data["components"]
                if not isinstance(components, dict):
                    raise ValueError("invalid charge lines")
                for key, value in components.items():
                    charges[key] = charges.get(key, 0) + value
            elif e.kind == "FILL":
                fill, reference = e.data["fill"], e.data["reference"]
                if not isinstance(fill, dict) or not isinstance(reference, int):
                    raise ValueError("invalid fill")
                friction += abs(fill["price"] - reference) * fill["qty"]
    if charges and sum(charges.values()) != fees:
        raise ArithmeticError("charge components disagree with ledger")
    with localcontext(Context(prec=38, rounding=ROUND_HALF_EVEN)):
        turnover = show(D(gross) * len(path) * 100 / sum(path))
    return {
        **statistics(start, path),
        "turnover_pct": turnover,
        "halts": sum(e.kind == "HALT" for r in runs for e in r.events),
        "trades": trades,
        "fills": fills,
        "partial_orders": partials,
        "rejections": rejects,
        "cancelled_shares": cancelled,
        "pending_orders": opened,
        "charges_paise": charges,
        "fees_paise": fees,
        "execution_drag_paise": friction,
    }
