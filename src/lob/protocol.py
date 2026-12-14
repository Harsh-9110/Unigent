"""Small ASCII replay format shared with the C++20 driver."""

import re
from collections.abc import Iterable

from .book import Book, Command


def number(s: str) -> int:
    if not re.fullmatch(r"-?[0-9]+", s) or not -(1 << 63) <= int(s) < 1 << 63:
        raise ValueError("expected signed 64-bit integer")
    return int(s)


def parse(line: str) -> Command:
    match line.split():
        case ["A", i, side, price, qty] if len(side) == 1:
            return Command.add(number(i), side, number(price), number(qty))
        case ["C", i]:
            return Command.cancel(number(i))
        case ["M", i, price, qty]:
            return Command.modify(number(i), number(price), number(qty))
        case _:
            raise ValueError("expected A id side price qty, C id or M id price qty")


def wire(commands: Iterable[Command]) -> bytes:
    lines = []
    for c in commands:
        if c.op == "A":
            lines.append(f"A {c.id} {c.side} {c.price} {c.qty}\n")
        elif c.op == "M":
            lines.append(f"M {c.id} {c.price} {c.qty}\n")
        elif c.op == "C":
            lines.append(f"C {c.id}\n")
        else:
            raise ValueError("unknown opcode")
    return "".join(lines).encode("ascii")


def replay(commands: Iterable[Command], audit: bool = False) -> bytes:
    book = Book()
    output = []

    def snapshot(seq: int) -> None:
        for side, price, i, q in book.snapshot():
            output.append(f"S {seq} {side} {price} {i} {q}\n")

    index = 0
    for index, c in enumerate(commands, 1):
        reply = book.apply(c)
        output.append(f"R {index} {reply.status}\n")
        for t in reply.trades:
            output.append(f"T {index} {t.maker} {t.taker} {t.price} {t.qty}\n")
        if audit:
            snapshot(index)
    if not audit:
        snapshot(index)
    return "".join(output).encode("ascii")
