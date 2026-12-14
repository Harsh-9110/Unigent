"""Preload once. Each pass starts from a fresh, empty book."""

import sys
from time import perf_counter_ns

from src.lob.book import Book, Command
from src.lob.protocol import parse


def batch(commands: list[Command]) -> tuple[int, int]:
    book = Book()
    trades = 0
    start = perf_counter_ns()
    for c in commands:
        trades += len(book.apply(c).trades)
    return perf_counter_ns() - start, trades


def measure(commands: list[Command]) -> None:
    _, warm = batch(commands)
    elapsed, total = batch(commands)
    book = Book()
    samples = [0] * len(commands)
    count = 0
    for i, c in enumerate(commands):
        start = perf_counter_ns()
        reply = book.apply(c)
        samples[i] = perf_counter_ns() - start
        count += len(reply.trades)
        del reply
    if warm != total or total != count:
        raise ValueError("inconsistent trial")
    print(elapsed, total)
    print("\n".join(map(str, samples)))


if __name__ == "__main__":
    measure([parse(line) for line in sys.stdin])
