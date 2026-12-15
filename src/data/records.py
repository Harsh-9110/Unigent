"""Strict CSV contracts. All prices are integer paise, all instants are UTC."""

import csv
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
LIMIT = 2**63 - 1
HEADERS = {
    "bars.csv": "session,symbol,series,open,high,low,close,volume",
    "calendar.csv": "session,close_ist,available_at",
    "instruments.csv": "instrument_id,symbol,series,valid_from,valid_to",
    "actions.csv": "action_id,instrument_id,kind,ex_date,known_at,numerator,denominator,cash_inr",
}
UDIFF = "TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,TtlTradgVol".split(",")
type Inputs = dict[str, bytes]
type Row = dict[str, str]


class DataError(ValueError):
    """A dataset cannot be certified for use."""


@dataclass(frozen=True)
class Bar:
    session: date
    instrument_id: str
    symbol: str
    series: str
    close_at: datetime
    available_at: datetime
    open: int
    high: int
    low: int
    close: int
    volume: int


@dataclass(frozen=True)
class Action:
    action_id: str
    instrument_id: str
    kind: str
    ex_date: date
    known_at: datetime
    numerator: int
    denominator: int
    cash_paise: int
    previous_close: int


@dataclass(frozen=True)
class Market:
    bars: tuple[Bar, ...]
    actions: tuple[Action, ...]


def rows(files: Inputs, name: str) -> Iterator[Row]:
    expected = HEADERS[name].split(",")
    try:
        reader = csv.reader(io.StringIO(files[name].decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader, [])
        if len(header) != len(set(header)) or "" in header:
            raise DataError(f"{name}: duplicate or empty header")
        if name == "bars.csv" and set(UDIFF) <= set(header):
            indices = [header.index(col) for col in UDIFF]
        elif header == expected:
            indices = list(range(len(header)))
        else:
            raise DataError(f"{name}: header must be {HEADERS[name]}")
        for line in reader:
            if len(line) != len(header):
                raise DataError(f"line {reader.line_num}: wrong number of columns")
            yield dict(zip(expected, (line[i].strip() for i in indices), strict=True))
    except (UnicodeError, csv.Error, KeyError) as e:
        raise DataError(f"{name}: invalid or absent CSV: {e}") from e


def day(value: str) -> date:
    try:
        d = date.fromisoformat(value)
        if d.isoformat() == value:
            return d
    except ValueError:
        pass
    raise DataError(f"invalid session date {value!r}")


def instant(value: str) -> datetime:
    # fromisoformat silently drops fractional digits past microseconds.
    if any(tail.strip("0") for tail in re.findall(r"[.,][0-9]{6}([0-9]+)", value)):
        raise DataError("timestamp precision exceeds microseconds")
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise DataError("timezone offset required")
        return stamp.astimezone(UTC)
    except DataError:
        raise
    except (ValueError, OverflowError) as e:
        raise DataError(f"invalid timestamp {value!r}") from e


def number(value: str, field: str) -> int:
    if not re.fullmatch(r"[0-9]{1,19}", value) or int(value) > LIMIT:
        raise DataError(f"invalid {field} {value!r}")
    return int(value)


def price(value: str) -> int:
    if not re.fullmatch(r"[0-9]{1,17}(?:\.[0-9]+)?", value):
        raise DataError(f"invalid price {value!r}")
    whole, _, fraction = value.partition(".")
    if fraction[2:].strip("0"):
        raise DataError(f"price precision below one paisa {value!r}")
    amount = int(whole) * 100 + int((fraction + "00")[:2])
    if not 0 < amount <= LIMIT:
        raise DataError("price outside positive Int64 range")
    return amount
