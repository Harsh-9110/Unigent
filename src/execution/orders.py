"""Immutable orders. A state change consumes either shares or the entire remainder."""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Literal

type Side = Literal["BUY", "SELL"]


class State(StrEnum):
    NEW = "NEW"
    ACK = "ACK"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


_NEXT = {
    State.NEW: {State.ACK, State.CANCELLED, State.REJECTED},
    State.ACK: {State.PARTIAL, State.FILLED, State.CANCELLED},
    State.PARTIAL: {State.PARTIAL, State.FILLED, State.CANCELLED},
}


def check_terms(order_id: str, instrument_id: str, side: Side, qty: int, price: int) -> None:
    if not order_id or not instrument_id or side not in ("BUY", "SELL"):
        raise ValueError("invalid identity or side")
    if any(type(n) is not int or n <= 0 for n in (qty, price)):
        raise ValueError("positive integer shares and price required")


@dataclass(frozen=True)
class Order:
    order_id: str
    instrument_id: str
    side: Side
    qty: int
    limit: int
    submitted: int
    eligible: int
    state: State = State.NEW
    filled: int = 0
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.state, State):
            raise ValueError("unknown order state")
        check_terms(self.order_id, self.instrument_id, self.side, self.qty, self.limit)
        if (
            type(self.submitted) is not int
            or type(self.eligible) is not int
            or not 0 <= self.submitted < self.eligible
        ):
            raise ValueError("order must wait for a later session")
        if type(self.filled) is not int or not 0 <= self.filled <= self.qty:
            raise ValueError("invalid cumulative quantity")
        if (self.state == State.FILLED) != (self.filled == self.qty):
            raise ValueError("invalid terminal fill")
        if self.state == State.PARTIAL and not self.filled:
            raise ValueError("empty partial")
        if self.filled and self.state in (State.NEW, State.ACK, State.REJECTED):
            raise ValueError("unexpected fill")

    @property
    def cancelled(self) -> int:
        return self.qty - self.filled if self.state == State.CANCELLED else 0

    @property
    def rejected(self) -> int:
        return self.qty if self.state == State.REJECTED else 0

    @property
    def remaining(self) -> int:
        return self.qty - self.filled - self.cancelled - self.rejected

    def move(self, state: State, *, qty: int = 0, reason: str = "") -> "Order":
        if state not in _NEXT.get(self.state, set()):
            raise ValueError(f"illegal transition {self.state} -> {state}")
        if type(qty) is not int or qty < 0 or (qty > 0) != (state in (State.PARTIAL, State.FILLED)):
            raise ValueError("invalid transition quantity")
        if state in (State.CANCELLED, State.REJECTED) and not reason:
            raise ValueError("reason required")
        return replace(self, state=state, filled=self.filled + qty, reason=reason)


@dataclass(frozen=True)
class Fill:
    fill_id: str
    order_id: str
    instrument_id: str
    side: Side
    qty: int
    price: int
    fee: int
    step: int

    def __post_init__(self) -> None:
        check_terms(self.order_id, self.instrument_id, self.side, self.qty, self.price)
        if (
            not self.fill_id
            or type(self.fee) is not int
            or self.fee < 0
            or type(self.step) is not int
            or self.step < 1
        ):
            raise ValueError("invalid fill")
