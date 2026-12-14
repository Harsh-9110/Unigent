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
