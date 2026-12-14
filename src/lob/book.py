"""Deterministic limit orders. Input order is the only clock."""

from bisect import bisect_left, insort
from collections import OrderedDict
from typing import NamedTuple


class Command(NamedTuple):
    op: str
    id: int
    side: str = "-"
    price: int = 0
    qty: int = 0

    @classmethod
    def add(cls, id_: int, side: str, price: int, qty: int) -> "Command":
        return cls("A", id_, side, price, qty)

    @classmethod
    def cancel(cls, id_: int) -> "Command":
        return cls("C", id_)

    @classmethod
    def modify(cls, id_: int, price: int, qty: int) -> "Command":
        return cls("M", id_, "-", price, qty)


class Trade(NamedTuple):
    maker: int
    taker: int
    price: int
    qty: int


class Reply(NamedTuple):
    status: str
    trades: list[Trade]


type Row = tuple[str, int, int, int]


class _Side:
    """Signed prices sort best first. Each level keeps its insertion order."""

    def __init__(self, sign: int) -> None:
        self.sign = sign
        self.keys: list[int] = []
        self.levels: dict[int, OrderedDict[int, int]] = {}

    def rest(self, key: int, id_: int, qty: int) -> None:
        if key not in self.levels:
            insort(self.keys, key)
            self.levels[key] = OrderedDict()
        self.levels[key][id_] = qty

    def remove(self, key: int, id_: int) -> None:
        level = self.levels[key]
        del level[id_]
        if not level:
            del self.levels[key]
            self.keys.pop(bisect_left(self.keys, key))


def positive(value: int) -> bool:
    return type(value) is int and 0 < value < 2**63


class Book:
    def __init__(self) -> None:
        self._sides = {"B": _Side(-1), "S": _Side(1)}
        self._live: dict[int, tuple[str, int]] = {}
        self._seen: set[int] = set()

    def apply(self, c: Command) -> Reply:
        if not positive(c.id):
            return Reply("INVALID", [])
        if c.op == "C":
            if c.side != "-" or c.price != 0 or c.qty != 0:
                return Reply("INVALID", [])
            live = self._live.pop(c.id, None)
            if not live:
                return Reply("UNKNOWN", [])
            side, key = live
            self._sides[side].remove(key, c.id)
            return Reply("OK", [])
        if not positive(c.price) or not positive(c.qty):
            return Reply("INVALID", [])
        if c.op == "A" and c.side in self._sides:
            if c.id in self._seen:
                return Reply("DUPLICATE", [])
            self._seen.add(c.id)
            side = c.side
        elif c.op == "M" and c.side == "-":
            live = self._live.get(c.id)
            if not live:
                return Reply("UNKNOWN", [])
            side, key = live
            own = self._sides[side]
            if c.price == key * own.sign and c.qty <= own.levels[key][c.id]:
                own.levels[key][c.id] = c.qty
                return Reply("OK", [])
            own.remove(key, c.id)
            del self._live[c.id]
        else:
            return Reply("INVALID", [])
        return self._match(c, side)

    def _match(self, c: Command, side: str) -> Reply:
        other = self._sides["S" if side == "B" else "B"]
        trades = []
        leaves = c.qty
        while leaves and other.keys and other.keys[0] <= other.sign * c.price:
            best = other.keys[0]
            queue = other.levels[best]
            maker = next(iter(queue))
            size = queue[maker]
            take = min(size, leaves)
            trades.append(Trade(maker, c.id, best * other.sign, take))
            leaves -= take
            if size == take:
                other.remove(best, maker)
                del self._live[maker]
            else:
                queue[maker] = size - take
        if leaves:
            own = self._sides[side]
            key = c.price * own.sign
            own.rest(key, c.id, leaves)
            self._live[c.id] = (side, key)
        return Reply("OK", trades)

    def snapshot(self) -> list[Row]:
        return [
            (side, key * book.sign, id_, qty)
            for side, book in self._sides.items()
            for key in book.keys
            for id_, qty in book.levels[key].items()
        ]
