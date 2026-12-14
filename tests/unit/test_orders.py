import pytest

from src.execution.orders import Order, State


def test_every_transition_and_conservation() -> None:
    new = Order("1", "X", "BUY", 10, 50, 0, 1)
    ack = new.move(State.ACK)
    partial = ack.move(State.PARTIAL, qty=3)
    second = partial.move(State.PARTIAL, qty=4)
    filled = second.move(State.FILLED, qty=3)
    cancelled = second.move(State.CANCELLED, reason="EXPIRY")
    rejected = new.move(State.REJECTED, reason="CASH")
    assert (cancelled.filled, cancelled.cancelled, cancelled.remaining) == (7, 3, 0)
    assert rejected.rejected == 10
    for o in (new, ack, partial, second, filled, cancelled, rejected):
        assert o.qty == o.filled + o.remaining + o.cancelled + o.rejected
        for target in State:
            allowed = {
                State.NEW: {State.ACK, State.REJECTED, State.CANCELLED},
                State.ACK: {State.PARTIAL, State.FILLED, State.CANCELLED},
                State.PARTIAL: {State.PARTIAL, State.FILLED, State.CANCELLED},
            }
            if target not in allowed.get(o.state, set()):
                with pytest.raises(ValueError):
                    o.move(target, reason="ILLEGAL")
    for qty in (0, -1, 10, 11):
        with pytest.raises(ValueError):
            ack.move(State.PARTIAL, qty=qty)
    with pytest.raises(ValueError):
        partial.move(State.FILLED, qty=6)


def test_rerouted_or_unapproved_orders_cannot_match() -> None:
    from datetime import UTC, datetime

    from src.data.records import Bar
    from src.execution.exchange import Config, match

    now = datetime(2025, 1, 1, 10, tzinfo=UTC)
    b = Bar(now.date(), "X", "X", "EQ", now, now, 50, 50, 50, 50, 100)
    order = Order("1", "X", "BUY", 1, 50, 0, 1)
    with pytest.raises(ValueError, match="eligible"):
        match(order, b, 1, Config())
    for step in (0, 2):
        with pytest.raises(ValueError, match="eligible"):
            match(order.move(State.ACK), b, step, Config())
    with pytest.raises(ValueError, match="eligible"):
        match(order.move(State.REJECTED, reason="CASH"), b, 1, Config())
