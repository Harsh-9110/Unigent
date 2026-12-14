"""One session at a time. Heap ties use stable instrument IDs and insertion sequence."""

import heapq
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from enum import IntEnum
from itertools import count


class Phase(IntEnum):
    CLOCK = 0
    ACTION = 1
    MARKET = 2
    MATCH = 3
    FILL = 4
    MARK = 5
    SIGNAL = 6
    ORDER = 7


class Queue:
    def __init__(self) -> None:
        self._tasks: list[tuple[Phase, str, int, Callable[[], None]]] = []
        self._serial = count()
        self.phase = Phase.CLOCK

    def add(self, phase: Phase, instrument: str, work: Callable[[], None]) -> None:
        if phase < self.phase:
            raise ValueError("cannot dispatch an event into an earlier phase")
        heapq.heappush(self._tasks, (phase, instrument, next(self._serial), work))

    def drain(self) -> None:
        while self._tasks:
            self.phase, _, _, work = heapq.heappop(self._tasks)
            work()


@dataclass(frozen=True)
class Event:
    seq: int
    session: date
    at: datetime
    phase: Phase
    kind: str
    instrument_id: str
    data: dict[str, object]
