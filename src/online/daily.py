"""Private terminal adapter for one newly completed exchange session."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from src.backtest.study import rupees
from src.data.records import HEADERS, IST, DataError
from src.paper.forward import Status, advance, latest
from src.risk.gateway import DEFAULT_LIMITS

from . import indstocks as feed

JOURNAL = "forward.sqlite3"


def show(status: Status) -> None:
    print(
        f"SIMULATED | {status.first} to {status.last} | {status.sessions} observations | killed={status.killed}"
    )
    print("Six separate accounts | frozen 14 Dec 2026 proxy costs | no broker execution")
    print("method      equity INR     net INR   vs hold INR    DD%    fills  pending rejects halt")
    for name, row in status.accounts.items():
        print(
            f"{name:10}",
            *(
                rupees(x).rjust(11)
                for x in (
                    row["equity"],
                    row["net_paise"],
                    row["equity"] - status.accounts["hold"]["equity"],
                )
            ),
            row["drawdown_pct"],
            row["fills"],
            row["pending_orders"],
            row["rejections"],
            row["halt"] or "-",
        )
    print(
        "Cold start. Rule signals need 21 sessions, ridge needs 60 completed training examples. No proof of profit."
    )


def collect(directory: Path, secret: Callable[[], str], clock: Callable[[], datetime]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / JOURNAL
    actions = directory / "actions.csv"
    previous = latest(path)
    now = clock().astimezone(IST)
    today = now.date()
    closed = []
    if previous:
        if previous.killed or previous.last > today:
            raise DataError("account killed or clock moved backwards")
        if previous.last == today:
            show(previous)
            return
        closed = [previous.last + timedelta(days=i) for i in range(1, (today - previous.last).days)]
        if closed:
            print("Dates between observations:", *(d.isoformat() for d in closed))
            if (
                input("Only if ALL were exchange holidays or non-trading days, type CLOSED: ")
                != "CLOSED"
            ):
                raise DataError("missing session, cannot backfill")
    if not actions.exists():
        with actions.open("x", encoding="utf-8") as f:
            f.write(HEADERS["actions.csv"] + "\n")
    print("Verify all corporate actions through today in", actions)
    close = input("Today's verified NSE session close in IST (HH:MM): ").strip()
    cutoff = datetime.combine(today, datetime.strptime(close, "%H:%M").time(), IST)
    if (
        not timedelta(0)
        <= now - cutoff
        <= timedelta(seconds=DEFAULT_LIMITS.max_publication_seconds)
    ):
        raise DataError("run after close and within two hours")
    symbols = (
        [] if previous else input("Five NSE EQ symbols, separated by spaces: ").upper().split()
    )
    token = secret()
    master = feed.fetch(feed.MASTER, token)
    names = previous.names if previous else feed.identify(master, symbols)
    ids = feed.resolve(master, names)
    print("Confirm symbols and ISINs:", *sorted(names.items()))
    if (
        input("Confirm today's completed raw daily candles, session and actions with YES: ")
        != "YES"
    ):
        raise DataError("cancelled")
    codes = sorted(ids.values())
    raw = feed.fetch(feed.daily_path(codes, today, today), token)
    del token
    received = clock().astimezone(IST)
    if received.date() != today or received < now:
        raise DataError("session changed or clock moved backwards")
    histories = feed.decode(raw, codes, today, today)
    quotes = {isin: histories[code][today] for isin, code in ids.items()}
    show(advance(path, received, close, names, quotes, actions.read_bytes(), closed))
