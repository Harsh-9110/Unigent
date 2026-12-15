"""One account and one virtual clock. Limits are simulation policy, not venue rules."""

from collections import deque
from dataclasses import astuple, dataclass
from datetime import datetime, timedelta

from src.execution.exchange import Config
from src.execution.orders import Order
from src.portfolio.ledger import Ledger


@dataclass(frozen=True)
class Limits:
    max_order_paise: int = 10_000_000
    max_shares: int = 10_000
    daily_loss_paise: int = 500_000
    orders_per_second: int = 20
    max_lag_seconds: int = 300
    max_publication_seconds: int = 7200

    def __post_init__(self) -> None:
        if any(type(x) is not int or x <= 0 for x in astuple(self)):
            raise ValueError("positive integer risk limits required")


class Gateway:
    def __init__(self, limits: Limits) -> None:
        self.limits = limits
        self.halt = ""
        self.connected = True
        self.fresh = self.breach = False
        self.published_at: datetime | None = None
        self.observed_at: datetime | None = None
        self.seen: set[str] = set()
        self.attempts: deque[datetime] = deque()

    def stop(self, reason: str) -> None:
        if self.halt != "CONFLICT" and (not self.halt or reason in {"CONFLICT", "KILL"}):
            self.halt = reason

    def observe(self, close: datetime, publication: datetime, received: datetime) -> None:
        self.fresh = (
            self.connected
            and all(t.utcoffset() is not None for t in (close, publication, received))
            and (self.observed_at is None or received >= self.observed_at)
            and 0 <= (publication - close).total_seconds() <= self.limits.max_publication_seconds
            and 0 <= (received - publication).total_seconds() <= self.limits.max_lag_seconds
        )
        if self.fresh:
            self.published_at = publication
            self.observed_at = received
        else:
            self.stop("STALE")

    def mark(self, previous: int, equity: int) -> bool:
        self.breach = previous - equity >= self.limits.daily_loss_paise
        if self.breach:
            self.stop("DAILY_LOSS")
        return self.breach

    def review(
        self,
        order: Order,
        book: Ledger,
        cfg: Config,
        at: datetime,
        budget: int | None,
        reference: int = 0,
    ) -> str | None:
        if order.order_id in self.seen:
            return "DUPLICATE_ID"
        self.seen.add(order.order_id)
        if self.halt or not self.connected or not self.fresh or at.utcoffset() is None:
            return self.halt or "STALE"
        if self.observed_at is None or at < self.observed_at:
            return "CLOCK"
        if self.published_at is None or at - self.published_at > timedelta(
            seconds=self.limits.max_lag_seconds
        ):
            self.fresh = False
            self.stop("STALE")
            return "STALE"
        if self.attempts and at < self.attempts[-1]:
            return "CLOCK"
        while self.attempts and self.attempts[0] <= at - timedelta(seconds=1):
            self.attempts.popleft()
        self.attempts.append(at)
        if len(self.attempts) > self.limits.orders_per_second:
            return "RATE"
        if order.qty * max(reference, order.limit) > self.limits.max_order_paise:
            return "MAX_ORDER"
        if (
            order.side == "BUY"
            and book.projected_long(order.instrument_id) + order.qty > self.limits.max_shares
        ):
            return "MAX_POSITION"
        try:
            book.reserve(order, cfg.fee(order.side), budget=budget)
        except ValueError as exc:
            if str(exc) in {"CASH", "SHARES", "DUPLICATE_ID"}:
                return str(exc)
            raise
        return None


DEFAULT_LIMITS = Limits()
