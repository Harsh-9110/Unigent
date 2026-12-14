"""Session boundaries and deadlines come from a validated, immutable market."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from itertools import groupby

from src.data.records import Action, Bar, Market


@dataclass(frozen=True)
class Frame:
    index: int
    at: datetime
    bars: tuple[Bar, ...]
    actions: tuple[Action, ...]


class ReplayFeed(tuple[Frame, ...]):
    def __new__(cls, market: Market) -> "ReplayFeed":
        actions: dict[date, list[Action]] = defaultdict(list)
        seen: set[str] = set()
        for a in sorted(market.actions, key=lambda x: (x.ex_date, x.instrument_id, x.action_id)):
            if a.action_id in seen:
                raise ValueError("duplicate action")
            seen.add(a.action_id)
            actions[a.ex_date].append(a)
        ordered = sorted(market.bars, key=lambda b: (b.session, b.instrument_id))
        frames: list[Frame] = []
        for session, group in groupby(ordered, key=lambda b: b.session):
            bars = tuple(group)
            at = bars[0].available_at
            if at.utcoffset() is None or (frames and at <= frames[-1].at):
                raise ValueError("invalid publication time")
            frames.append(Frame(len(frames), at, bars, tuple(actions.pop(session, ()))))
        if not frames or actions:
            raise ValueError("missing session")
        return super().__new__(cls, frames)
