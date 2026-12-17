"""Long-only target portfolios. One signal every five sessions from visible prices."""

from dataclasses import dataclass
from fractions import Fraction
from typing import ClassVar

from .interface import View
from .optimize import allocate
from .ridge import predict

RULES = ("trend", "breakout", "pullback", "ridge", "optimized")


def bps(last: int, first: int) -> int:
    return (last - first) * 10_000 // first


def signal(rule: str, h: tuple[int, ...]) -> int:
    if len(h) < 21:
        return 0
    trend = bps(h[-1], h[-21])
    recent = bps(h[-1], h[-6])
    if rule == "trend":
        return trend if recent > 0 else 0
    if rule == "breakout":
        return bps(h[-1], max(h[-21:-1]))
    # Moderate pullbacks only, within a positive 20-session trend.
    return -recent if trend > 0 and -600 <= recent <= -100 else 0


def ranked(scores: dict[str, int]) -> dict[str, int]:
    budget = 85
    weights = {}
    for key in sorted(scores, key=lambda k: (-scores[k], k)):
        weights[key] = min(30, budget) if scores[key] > 0 else 0
        budget -= weights[key]
    return weights


@dataclass(frozen=True)
class Active:
    rule: str
    cash: int
    lookback: ClassVar[int] = 80

    def __post_init__(self) -> None:
        if self.rule not in RULES or type(self.cash) is not int or self.cash <= 0:
            raise ValueError("invalid rule or capital")

    def on_close(self, view: View) -> dict[str, int]:
        if view.step % 5:
            return {}
        histories = {
            i: tuple(round(Fraction(p) * 10_000) for p in h)
            for i, h in (view.exact_history or view.history).items()
        }
        if any(min(h) <= 0 for h in histories.values()):
            raise ValueError("adjusted price below signal precision")
        scores = (
            predict(histories)
            if self.rule in ("ridge", "optimized")
            else {i: signal(self.rule, h) for i, h in histories.items()}
        )
        weights = allocate(scores, histories) if self.rule == "optimized" else ranked(scores)
        targets = {i: self.cash * weights[i] // (100 * price) for i, price in view.closes.items()}
        # Scale incremental buys together. Sells release no cash at this decision.
        buys = {i: max(0, target - view.positions.get(i, 0)) for i, target in targets.items()}
        required = sum(qty * view.closes[i] for i, qty in buys.items())
        budget = max(0, view.available_cash) * 85 // 100
        if required > budget:
            for i, qty in buys.items():
                targets[i] -= qty - qty * budget // required
        return targets
