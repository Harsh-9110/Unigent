"""Hand-computed examples. Prices are integer paise and quantity means leaves."""

import pytest

from src.lob.book import Book, Command, Reply, Trade


def test_sweep_best_then_fifo_and_maker_partial() -> None:
    b = Book()
    for id_, price, qty in [(1, 105, 3), (2, 102, 4), (3, 102, 6), (4, 103, 2)]:
        assert b.apply(Command.add(id_, "S", price, qty)) == Reply("OK", [])
    assert b.apply(Command.add(5, "B", 104, 9)) == Reply(
        "OK", [Trade(2, 5, 102, 4), Trade(3, 5, 102, 5)]
    )
    assert b.snapshot() == [("S", 102, 3, 1), ("S", 103, 4, 2), ("S", 105, 1, 3)]
    assert b.apply(Command.add(6, "B", 103, 7)).trades == [Trade(3, 6, 102, 1), Trade(4, 6, 103, 2)]
    assert b.snapshot() == [("B", 103, 6, 4), ("S", 105, 1, 3)]
    assert b.apply(Command.add(7, "S", 100, 3)).trades == [Trade(6, 7, 103, 3)]
    assert b.apply(Command.cancel(6)).status == "OK"
    assert b.snapshot() == [("S", 105, 1, 3)]


def test_amend_priority_and_absolute_leaves() -> None:
    b = Book()
    for n in (1, 2, 3):
        b.apply(Command.add(n, "B", 100, 8))
    b.apply(Command.add(4, "S", 100, 2))
    b.apply(Command.modify(1, 100, 5))
    b.apply(Command.modify(2, 100, 8))
    assert b.snapshot() == [("B", 100, 1, 5), ("B", 100, 2, 8), ("B", 100, 3, 8)]
    b.apply(Command.modify(1, 100, 6))
    b.apply(Command.cancel(3))
    assert b.apply(Command.add(5, "S", 95, 10)).trades == [Trade(2, 5, 100, 8), Trade(1, 5, 100, 2)]
    assert b.snapshot() == [("B", 100, 1, 4)]


def test_reprice_can_take_and_rest_or_join_existing_queue() -> None:
    b = Book()
    for n, price in enumerate([105, 106, 108], 1):
        b.apply(Command.add(n, "S", price, 2))
    b.apply(Command.modify(1, 106, 1))
    assert b.snapshot() == [("S", 106, 2, 2), ("S", 106, 1, 1), ("S", 108, 3, 2)]
    b.apply(Command.add(4, "B", 100, 9))
    assert b.apply(Command.modify(4, 107, 7)).trades == [Trade(2, 4, 106, 2), Trade(1, 4, 106, 1)]
    assert b.snapshot() == [("B", 107, 4, 4), ("S", 108, 3, 2)]
    assert b.apply(Command.modify(3, 107, 4)).trades == [Trade(4, 3, 107, 4)]
    assert not b.snapshot()
    assert b.apply(Command.add(4, "S", 10, 1)).status == "DUPLICATE"


def test_rejection_is_atomic_and_id_cannot_be_recycled() -> None:
    b = Book()
    b.apply(Command.add(1, "B", 100, 5))
    b.apply(Command.add(2, "B", 100, 6))
    before = b.snapshot()
    for cmd, status in [
        (Command.add(0, "S", 100, 1), "INVALID"),
        (Command.add(3, "X", 100, 1), "INVALID"),
        (Command.add(3, "S", 1 << 63, 1), "INVALID"),
        (Command.add(1, "S", 1, 5), "DUPLICATE"),
        (Command.modify(1, 200, 0), "INVALID"),
        (Command.cancel(9), "UNKNOWN"),
        (Command.modify(9, 100, 5), "UNKNOWN"),
    ]:
        assert b.apply(cmd) == Reply(status, [])
        assert b.snapshot() == before
    b.apply(Command.cancel(1))
    assert b.apply(Command.add(1, "S", 10, 1)).status == "DUPLICATE"
    assert b.apply(Command.cancel(1)).status == "UNKNOWN"
    assert b.apply(Command.add(3, "S", 1, 1)).trades == [Trade(2, 3, 100, 1)]


@pytest.mark.parametrize("side", ["B", "S"])
def test_full_integer_range(side: str) -> None:
    b = Book()
    top = 2**63 - 1
    assert b.apply(Command.add(top, side, top, top)).status == "OK"
    assert b.apply(Command.add(1, "S" if side == "B" else "B", top, 1)).trades == [
        Trade(top, 1, top, 1)
    ]
    assert b.snapshot() == [(side, top, top, top - 1)]
