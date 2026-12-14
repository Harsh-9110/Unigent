"""Resolve symbols against dated metadata and validate the full session grid."""

from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from fractions import Fraction
from itertools import pairwise

from .records import (
    IST,
    Action,
    Bar,
    Inputs,
    Market,
    Row,
    day,
    instant,
    number,
    price,
    rows,
)
from .records import DataError as DataError

type Calendar = dict[date, tuple[datetime, datetime]]
type Key = tuple[date, str]


def sessions(files: Inputs) -> Calendar:
    calendar: Calendar = {}
    seen: set[date] = set()
    for r in rows(files, "calendar.csv"):
        d = day(r["session"])
        if d in seen:
            raise DataError(f"duplicate calendar date {d}")
        seen.add(d)
        if r["close_ist"] == "CLOSED":
            if r["available_at"]:
                raise DataError(f"closed_session with availability {d}")
            continue
        try:
            t = datetime.strptime(r["close_ist"], "%H:%M").time()
        except ValueError as e:
            raise DataError(f"invalid close time on {d}") from e
        close = datetime.combine(d, t, IST).astimezone(UTC)
        published = instant(r["available_at"])
        if published < close:
            raise DataError(f"availability before close {d}")
        calendar[d] = (close, published)
    if not calendar or (max(seen) - min(seen)).days + 1 != len(seen):
        raise DataError("calendar_gap: include every date, marking closed days explicitly")
    ordered = [calendar[d][1] for d in sorted(calendar)]
    if any(a >= b for a, b in pairwise(ordered)):
        raise DataError("availability must increase by session")
    return calendar


def universe(files: Inputs, calendar: Calendar) -> dict[Key, str]:
    mapping: dict[Key, str] = {}
    occupied: set[Key] = set()
    windows: dict[str, list[tuple[date, date]]] = defaultdict(list)
    for r in rows(files, "instruments.csv"):
        start, end = day(r["valid_from"]), day(r["valid_to"])
        symbol, i = r["symbol"], r["instrument_id"]
        if not i or not symbol or r["series"] != "EQ" or start > end:
            raise DataError("invalid instrument metadata or unsupported series")
        windows[i].append((start, end))
        for d in calendar:
            if start <= d <= end:
                if (d, symbol) in mapping or (d, i) in occupied:
                    raise DataError(f"overlap in instrument metadata {d} {symbol}")
                mapping[d, symbol] = i
                occupied.add((d, i))
    for i, ranges in windows.items():
        ordered = sorted(ranges)
        for (_, last), (first, _) in pairwise(ordered):
            if first - last != timedelta(days=1):
                raise DataError(f"overlap or gap in symbol history for {i}")
    if not mapping:
        raise DataError("empty instrument universe")
    return mapping


def parse_bar(r: Row, calendar: Calendar, mapping: dict[Key, str]) -> Bar:
    d, symbol = day(r["session"]), r["symbol"]
    if d not in calendar:
        raise DataError(f"closed_session or unlisted date {d}")
    if r["series"] != "EQ" or (d, symbol) not in mapping:
        raise DataError(f"unknown_symbol {symbol} or unsupported series on {d}")
    o, h, low, c = (price(r[k]) for k in ("open", "high", "low", "close"))
    if not low <= min(o, c) <= max(o, c) <= h:
        raise DataError(f"ohlc inconsistent for {symbol} on {d}")
    if r["volume"].startswith("-"):
        raise DataError("negative_volume")
    return Bar(
        d,
        mapping[d, symbol],
        symbol,
        "EQ",
        *calendar[d],
        o,
        h,
        low,
        c,
        number(r["volume"], "volume"),
    )


def parse_action(r: Row, bar: Bar, prev: Bar) -> Action:
    kind = r["kind"]
    known = instant(r["known_at"])
    if known > bar.available_at:
        raise DataError(f"action unavailable by ex-date publication {bar.session}")
    cash = 0
    n = d = 1
    if kind == "DIVIDEND":
        cash = price(r["cash_inr"])
        if r["numerator"] or r["denominator"] or cash >= prev.close:
            raise DataError("invalid dividend terms")
    elif kind in {"SPLIT", "BONUS"}:
        n = number(r["numerator"], "ratio")
        d = number(r["denominator"], "ratio")
        if n == 0 or d == 0 or r["cash_inr"] or (kind == "SPLIT" and n == d):
            raise DataError("invalid ratio or cash on share event")
    else:
        raise DataError(f"unknown action {kind}")
    return Action(
        r["action_id"], bar.instrument_id, kind, bar.session, known, n, d, cash, prev.close
    )


def factor(a: Action) -> Fraction:
    if a.kind == "DIVIDEND":
        return Fraction(a.previous_close - a.cash_paise, a.previous_close)
    total = a.numerator + (a.denominator if a.kind == "BONUS" else 0)
    return Fraction(a.denominator, total)


def load(files: Inputs, max_jump_bps: int = 3000) -> Market:
    if type(max_jump_bps) is not int or max_jump_bps <= 0:
        raise DataError("invalid max_jump_bps")
    calendar = sessions(files)
    mapping = universe(files, calendar)
    bars: dict[Key, Bar] = {}
    for line, r in enumerate(rows(files, "bars.csv"), 2):
        try:
            b = parse_bar(r, calendar, mapping)
        except DataError as e:
            raise DataError(f"bars.csv:{line}: {e}") from e
        key = b.session, b.instrument_id
        if key in bars:
            raise DataError(f"duplicate bar {key}")
        bars[key] = b
    for (session, _), i in sorted(mapping.items()):
        if (session, i) not in bars:
            raise DataError(f"missing_session {session} for {i}")
    pending: dict[Key, Row] = {}
    ids: set[str] = set()
    for r in rows(files, "actions.csv"):
        key = day(r["ex_date"]), r["instrument_id"]
        if not r["action_id"] or r["action_id"] in ids or key in pending:
            raise DataError("duplicate or missing action ID or conflicting ex-date")
        if key not in bars:
            raise DataError(f"unmatched action {key}")
        pending[key] = r
        ids.add(r["action_id"])
    previous: dict[str, Bar] = {}
    actions: list[Action] = []
    ordered = tuple(bars[k] for k in sorted(bars))
    for b in ordered:
        i = b.instrument_id
        key = b.session, i
        prev = previous.get(i)
        if key in pending and prev is None:
            raise DataError(f"missing prior session for action {key}")
        if prev is not None:
            reference = Fraction(prev.close)
            if key in pending:
                action = parse_action(pending[key], b, prev)
                actions.append(action)
                reference *= factor(action)
            if abs(b.close - reference) * 10000 > reference * max_jump_bps:
                raise DataError(f"price_jump {key}: review raw prices and actions")
        previous[i] = b
    return Market(ordered, tuple(actions))
