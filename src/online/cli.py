"""Private terminal only. No web listener or public dashboard integration."""

import csv
import os
import re
import sqlite3
import sys
import warnings
from contextlib import closing
from datetime import date, datetime, timedelta
from getpass import GetPassWarning, getpass
from pathlib import Path
from tempfile import TemporaryDirectory

from src.backtest.experiments import Registry, provenance
from src.backtest.lab import compare
from src.backtest.report import DEFAULT_CONFIG, settings
from src.backtest.stress import stress
from src.backtest.study import rupees, study, windows
from src.data import five
from src.data.bundle import ingest, inputs, verify
from src.data.market import sessions, universe
from src.data.records import HEADERS, IST, DataError, day
from src.execution.charges import Schedule
from src.paper import forward
from src.paper.broker import PaperBroker
from src.paper.feed import ReplayFeed
from src.strategy.interface import MovingAverage

from . import daily
from . import indstocks as feed

ROOT = Path(__file__).resolve().parents[2]


def secret() -> str:
    if not sys.stdin.isatty() or not sys.stderr.isatty() or os.environ.get("CI"):
        raise DataError("use a private interactive terminal outside CI")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            return getpass("INDstocks token (hidden, never paste into chat): ")
        except GetPassWarning:
            raise DataError("terminal cannot hide input") from None


def probe(today: date) -> None:
    # Single code from the public historical-data example. Exclude today's candle.
    codes = ["NSE_3045"]
    start, end = today - timedelta(days=14), today - timedelta(days=1)
    path = feed.daily_path(codes, start, end)
    result = feed.decode(feed.fetch(path, secret()), codes, start, end)
    print(
        f"INDstocks responded with {len(result[codes[0]])} daily candles. No prices saved or trades made."
    )


def research(today: date, *, advanced: bool = False) -> None:
    source = ROOT / "private/indstocks"
    meta = {name: (source / name).read_bytes() for name in HEADERS if name != "bars.csv"}
    calendar = sessions(meta)
    mapping = universe(meta, calendar)
    first, last = min(calendar), max(calendar)
    windows(len(calendar))
    if advanced and len(calendar) < 120:
        raise DataError("lab needs at least 120 sessions")
    if last >= today or (last - first).days >= 365:
        raise DataError("use 63 or more completed sessions in at most 365 calendar days")
    rules = Schedule.read()
    rules.period(first)
    rules.period(last)
    names = {i: s for (d, s), i in mapping.items() if d == last}
    if (
        len(names) != 5
        or set(mapping.values()) != set(names)
        or len(mapping) != 5 * len(calendar)
        or any(not re.fullmatch(r"IN[A-Z0-9]{9}[0-9]", i) for i in names)
    ):
        raise DataError("supply five verified NSE EQ ISINs throughout the entire calendar")
    token = secret()
    ids = feed.resolve(feed.fetch(feed.MASTER, token), names)
    codes = sorted(ids.values())
    raw = feed.fetch(feed.daily_path(codes, first, last), token)
    del token
    histories = feed.decode(raw, codes, first, last)
    if any(h.keys() != calendar.keys() for h in histories.values()):
        raise DataError("daily coverage disagrees with the independently verified calendar")
    # Keep the raw provider response out of the repository and public demo.
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for name, data in meta.items():
            (stage / name).write_bytes(data)
        (stage / "prices").mkdir()
        with (stage / "prices" / "daily.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(five.BARS)
            for (d, symbol), isin in sorted(mapping.items()):
                w.writerow([d, symbol, "EQ", *histories[ids[isin]][d]])
        store = ROOT / "artifacts/datasets"
        if advanced:
            files = five.convert(stage)
            with TemporaryDirectory() as temp:
                for filename, content in files.items():
                    (Path(temp) / filename).write_bytes(content)
                compare(ingest(store, source=Path(temp)), store)
        else:
            five.research(stage, store)


def simulate() -> None:
    store = ROOT / "artifacts/online-practice-v2"
    cfg = settings(DEFAULT_CONFIG)
    print("Synthetic daily prices | no broker connection")
    print(f"Paper account opening balance INR {rupees(cfg.cash)}")
    folder = ingest(store, seed=42)
    manifest = verify(folder)
    with closing(Registry(store, folder, manifest)) as registry:
        registry.expose()
        code = registry.meta["code_sha256"]
    replay = ReplayFeed(inputs(folder, manifest))
    with PaperBroker(
        store / "online-paper.sqlite3",
        "practice",
        replay,
        MovingAverage(),
        cfg,
        charges=Schedule.read(),
        dataset=folder.name,
        code_digest=code,
    ) as account:
        account.replay()
        account.reconcile()
        print(
            f"Paper replay | {account.cursor}/{len(replay)} sessions | {len(account.result().fills)} fills | equity INR {rupees(account.balance.equity)} | halt {account.halt or 'none'}"
        )
    print("Separate synthetic study | strategy versus buy-and-hold")
    study(ingest(store, seed=314159, days=500), store)


def main(argv: list[str]) -> int:
    print("UNIGENT  /  SIMULATED  /  NO LIVE ORDERS")
    try:
        if os.getenv("DEMO_MODE", "0").lower().strip() not in {"0", "false", "no", "off"}:
            raise DataError("DEMO_MODE forbids this private workflow")
        if not argv or argv == ["practice"]:
            simulate()
        elif argv == ["stress"]:
            stress(ROOT / "artifacts/stress")
        elif argv == ["lab"]:
            meta = provenance()
            store = (
                ROOT
                / "artifacts/lab-practice"
                / (meta["code_sha256"][:12] + "-" + meta["commit"][:12])
            )
            compare(ingest(store, seed=20261217, days=365, basket=True), store)
        elif len(argv) == 3 and argv[0] == "init":
            five.initialize(ROOT / "private/indstocks", day(argv[1]), day(argv[2]))
            print("Check private/indstocks against docs/online.md. Existing templates preserved.")
        elif argv in (["forward-status"], ["forward-kill"]):
            daily.show(
                forward.status(
                    ROOT / "private/forward" / daily.JOURNAL, kill=argv == ["forward-kill"]
                )
            )
        elif argv in (["check"], ["research"], ["lab-data"], ["forward"]):
            if not sys.stdin.isatty() or os.environ.get("CI"):
                raise DataError("use a private terminal outside CI")
            print("Only proceed if your terms permit this private use of INDstocks data.")
            if argv != ["check"]:
                print(
                    "Research stores normalized data here. Confirm retention rights, raw prices, calendar, ISIN history, publication times and actions."
                )
            if input("Type YES to confirm or Enter to cancel (no token here): ") != "YES":
                raise DataError("cancelled before authentication")
            if argv == ["forward"]:
                daily.collect(ROOT / "private/forward", secret, lambda: datetime.now(IST))
                return 0
            # Historical research excludes today's unfinished session.
            today = datetime.now(IST).date()
            if argv == ["check"]:
                probe(today)
            else:
                research(today, advanced=argv == ["lab-data"])
        else:
            raise DataError(
                "usage: bash online.sh [practice | check | init START END | research | lab | stress | lab-data | forward | forward-status | forward-kill]"
            )
        return 0
    except sqlite3.Error:
        print(
            "Stopped. Private database unavailable or damaged. Preserve the journal.",
            file=sys.stderr,
        )
    except (ValueError, OSError, ArithmeticError) as err:
        print(f"Stopped. {err}", file=sys.stderr)
    except (KeyboardInterrupt, EOFError):
        print("Cancelled.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
