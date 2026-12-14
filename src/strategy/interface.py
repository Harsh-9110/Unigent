"""Trusted strategies express whole-share targets, never instructions to an exchange."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class View:
    step: int
    session: date
    available_at: datetime
    history: Mapping[str, tuple[Decimal, ...]]
    closes: Mapping[str, int]
    positions: Mapping[str, int]
    available_cash: int


class Strategy(Protocol):
    def on_close(self, view: View) -> Mapping[str, int]:
        """Omitting an instrument leaves its existing order and position unchanged."""
        ...


@dataclass(frozen=True)
class BuyAndHold:
    shares: int = 10

    def __post_init__(self) -> None:
        if type(self.shares) is not int or self.shares < 1:
            raise ValueError("positive shares required")

    lookback = 2

    def on_close(self, view: View) -> dict[str, int]:
        # Submit once per instrument. Do not rebalance a split back to its old units.
        return {i: self.shares for i, h in view.history.items() if len(h) == 1}


@dataclass(frozen=True)
class MovingAverage:
    fast: int = 3
    slow: int = 10
    shares: int = 10

    def __post_init__(self) -> None:
        if (
            any(type(n) is not int for n in (self.fast, self.slow, self.shares))
            or not 0 < self.fast < self.slow
            or self.shares <= 0
        ):
            raise ValueError("require 0 < fast < slow and positive shares")

    @property
    def lookback(self) -> int:
        return self.slow

    def on_close(self, view: View) -> dict[str, int]:
        targets = {}
        for i, h in view.history.items():
            if len(h) >= self.slow:
                fast = sum(h[-self.fast :]) * self.slow
                slow = sum(h[-self.slow :]) * self.fast
                targets[i] = self.shares if fast > slow else 0
        return targets
