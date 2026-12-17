"""Append one observed close, atomically reconcile all six virtual accounts."""

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from src.backtest.engine import SessionEngine, result
from src.backtest.experiments import provenance
from src.backtest.metrics import measure
from src.backtest.report import DEFAULT_CONFIG, settings
from src.backtest.result import encode
from src.backtest.study import Basket, allocations
from src.data.market import load
from src.data.records import HEADERS, IST, DataError, Market
from src.execution.charges import CostBook, Schedule
from src.risk.gateway import DEFAULT_LIMITS
from src.strategy.active import RULES, Active
from src.strategy.interface import Strategy

from .feed import ReplayFeed
from .recovery import Account


@dataclass(frozen=True)
class Status:
    first: date
    last: date
    sessions: int
    names: dict[str, str]
    killed: bool
    accounts: dict[str, dict[str, Any]]


def scenario() -> Schedule:
    base = Schedule.read()
    anchor = date(2026, 12, 14)
    version = "frozen-2026-12-14-paper-proxy"
    period = replace(base.period(anchor), start=anchor, end=date.max)
    return replace(
        base,
        version=version,
        periods=(period,),
        digest=sha256(encode([base.digest, version])).hexdigest(),
    )


def rebuild(rows: list[dict[str, Any]], actions: bytes) -> Market:
    files = {k: [v] for k, v in HEADERS.items()}
    names = rows[0]["names"]
    for isin, symbol in sorted(names.items()):
        files["instruments.csv"].append(f"{isin},{symbol},EQ,{rows[0]['day']},{rows[-1]['day']}")
    for row in rows:
        d = row["day"]
        for closed in row["closed"]:
            files["calendar.csv"].append(f"{closed},CLOSED,")
        files["calendar.csv"].append(f"{d},{row['close']},{row['at']}")
        for isin, prices in sorted(row["quotes"].items()):
            files["bars.csv"].append(",".join([d, names[isin], "EQ", *prices]))
    return load(
        {k: ("\n".join(v) + "\n").encode() for k, v in files.items()} | {"actions.csv": actions}
    )


def replay(market: Market, killed: bool) -> tuple[Status, bytes]:
    cfg = settings(DEFAULT_CONFIG)
    rules = scenario()
    feed = ReplayFeed(market)
    summary = {}
    traces = {}
    for name in ("hold", *RULES):
        strategy: Strategy = (
            Basket("hold", allocations(market, cfg)) if name == "hold" else Active(name, cfg.cash)
        )
        e = SessionEngine(strategy, cfg, CostBook(rules, 1), DEFAULT_LIMITS)
        account = Account(e, feed)
        for frame in feed:
            e.session_batch(frame.index, list(frame.bars), list(frame.actions))
        if killed:
            account.command("kill", "stop", feed[-1].at, None)
        r = result(e, "forward")
        traces[name] = json.loads(r.encode())
        summary[name] = {
            **measure([r]),
            "halt": e.gateway.halt,
            "equity": account.balance.equity,
            "available": account.balance.available,
            "positions": account.balance.positions,
        }
    names = {b.instrument_id: b.symbol for b in feed[-1].bars}
    return Status(
        market.bars[0].session, market.bars[-1].session, len(feed), names, killed, summary
    ), encode(traces)


def restore(db: sqlite3.Connection) -> tuple[list[dict[str, Any]], bytes, Status | None]:
    raw = [r[0] for r in db.execute("SELECT observation FROM daily ORDER BY session")]
    state = db.execute("SELECT actions,killed,code,trace,digest FROM state").fetchone()
    if not raw and not state:
        return [], b"", None
    if not raw or not state:
        raise DataError("forward integrity failure")
    actions, killed, code, trace, digest = state
    if code != provenance()["code_sha256"]:
        raise DataError("forward code changed, restore the original revision")
    if sha256(b"".join(raw) + actions + trace).hexdigest() != digest:
        raise DataError("forward integrity failure")
    rows = [json.loads(r) for r in raw]
    previous, actual = replay(rebuild(rows, actions), bool(killed))
    if trace != actual:
        raise DataError("forward reconciliation failed")
    return rows, actions, previous


def save(db: sqlite3.Connection, actions: bytes, killed: bool, trace: bytes) -> None:
    facts = b"".join(r[0] for r in db.execute("SELECT observation FROM daily ORDER BY session"))
    digest = sha256(facts + actions + trace).hexdigest()
    db.execute(
        "INSERT OR REPLACE INTO state VALUES(1,?,?,?,?,?)",
        (actions, killed, provenance()["code_sha256"], trace, digest),
    )


def status(path: Path, *, kill: bool = False) -> Status:
    if not path.is_file():
        raise DataError("no forward account yet")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows, actions, last = restore(db)
        if not last:
            raise DataError("no forward account yet")
        if kill and not last.killed:
            last, trace = replay(rebuild(rows, actions), True)
            save(db, actions, True, trace)
        return last


def latest(path: Path) -> Status | None:
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN")
        return restore(db)[2]


def advance(
    path: Path,
    at: datetime,
    close: str,
    names: dict[str, str],
    quotes: dict[str, tuple[str, ...]],
    actions: bytes,
    closed: list[date],
) -> Status:
    if at.utcoffset() is None:
        raise DataError("receipt requires timezone")
    today = at.astimezone(IST).date()
    if (
        len(names) != 5
        or names.keys() != quotes.keys()
        or any(
            not re.fullmatch(r"IN[A-Z0-9]{9}[0-9]", i) or not re.fullmatch(r"[A-Z0-9&.-]{1,32}", s)
            for i, s in names.items()
        )
    ):
        raise DataError("need five verified NSE cash identities")
    if not re.fullmatch(r"[0-9]{2}:[0-9]{2}", close):
        raise DataError("use HH:MM IST")
    cutoff = datetime.combine(today, datetime.strptime(close, "%H:%M").time(), IST)
    if not timedelta(0) <= at - cutoff <= timedelta(seconds=DEFAULT_LIMITS.max_publication_seconds):
        raise DataError("early or stale closing observation")
    observation = encode(
        dict(
            day=today, at=at.astimezone(UTC), names=names, quotes=quotes, closed=closed, close=close
        )
    )
    row = json.loads(observation)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS daily(session TEXT PRIMARY KEY,observation BLOB NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1),actions BLOB,killed INTEGER,code TEXT,trace BLOB,digest TEXT)"
        )
        db.execute("BEGIN IMMEDIATE")
        rows, old_actions, last = restore(db)
        if last:
            if last.killed:
                raise DataError("account killed")
            if last.names != names or today < last.last:
                raise DataError("cannot change universe or backfill")
            if today == last.last:
                if (
                    any(row[k] != rows[-1][k] for k in ("close", "quotes"))
                    or old_actions != actions
                ):
                    raise DataError("conflicting duplicate")
                return last
        gap = (
            [last.last + timedelta(days=i) for i in range(1, (today - last.last).days)]
            if last
            else []
        )
        if gap != closed:
            raise DataError("calendar gap, no backfilling missed sessions")
        market = rebuild(rows + [row], actions)
        if (
            rows
            and tuple(a for a in market.actions if a.ex_date < today)
            != rebuild(rows, old_actions).actions
        ):
            raise DataError("historical actions changed")
        db.execute("INSERT INTO daily VALUES(?,?)", (today.isoformat(), observation))
        updated, trace = replay(market, False)
        save(db, actions, False, trace)
        return updated
