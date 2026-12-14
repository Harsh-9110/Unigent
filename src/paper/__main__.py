"""Offline paper replay and account controls. All monetary output is in paise."""

import argparse
import os
import sys
import tomllib
from contextlib import closing
from dataclasses import asdict, fields
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from src.backtest.experiments import Registry
from src.backtest.report import DEFAULT_CONFIG, inputs, settings
from src.data.bundle import ingest, verify
from src.data.records import instant
from src.execution.charges import Schedule
from src.risk.gateway import Limits
from src.strategy.interface import BuyAndHold, MovingAverage

from .broker import PaperBroker
from .feed import ReplayFeed
from .store import StaleWriter, canonical


def policy(path: Path) -> Limits:
    values = tomllib.loads(path.read_text(encoding="utf-8"))
    if set(values) != {f.name for f in fields(Limits)}:
        raise ValueError("risk policy must specify every limit")
    return Limits(**values)


def main() -> int:
    controls = ("kill", "reset", "tick", "disconnect", "reconnect")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        nargs="?",
        default="run",
        choices=("run", "status", "step", "reconcile", *controls),
    )
    parser.add_argument("--run-id", default="demo")
    parser.add_argument("--store", type=Path, default=Path("artifacts/datasets"))
    parser.add_argument("--input", default="")
    parser.add_argument("--strategy", choices=("ma", "hold"), default="ma")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--risk", type=Path, default=DEFAULT_CONFIG.with_name("risk.toml"))
    parser.add_argument("--count", default="")
    parser.add_argument("--at", default="")
    parser.add_argument("--command-id", default="")
    args = parser.parse_args()
    if args.action in controls and not args.command_id.strip():
        parser.error("controls require a unique --command-id for retries")
    if args.count and args.action != "run":
        parser.error("--count applies only to run")
    if args.at and args.action not in (*controls, "step"):
        parser.error("--at applies only to controls or step")
    try:
        at = instant(args.at) if args.at else None
        count = int(args.count) if args.count else None
        limits = policy(args.risk)
        cfg = settings(args.config)
        folder = ingest(
            args.store, source=Path(args.input) if args.input else None, seed=args.seed, days=100
        )
        manifest = verify(folder)
        with closing(Registry(args.store, folder, manifest)) as log:
            log.expose()
            code = log.meta["code_sha256"]
        feed = ReplayFeed(inputs(folder, manifest))
        target: Path | str = os.environ.get("UNIGENT_PAPER_DB", args.store / "paper.sqlite3")
        strategy = MovingAverage() if args.strategy == "ma" else BuyAndHold()
        with PaperBroker(
            target,
            args.run_id,
            feed,
            strategy,
            cfg,
            limits=limits,
            charges=Schedule.read(),
            dataset=folder.name,
            create=args.action == "run",
            code_digest=code,
        ) as paper:
            applied = True
            if args.action == "run":
                paper.replay(count)
                applied = not paper.halt
            elif args.action == "step":
                applied = paper.cursor < len(feed) and paper.send(feed[paper.cursor], received=at)
            elif args.action == "reconcile":
                paper.reconcile()
            elif args.action in controls:
                applied = paper.control(args.action, args.command_id, at)
            result = paper.result()
            print(
                canonical(
                    dict(
                        run=args.run_id,
                        action=args.action,
                        applied=applied,
                        mode="simulation",
                        cursor=paper.cursor,
                        sessions=len(feed),
                        halt=paper.halt,
                        fresh=paper.fresh,
                        connected=paper.connected,
                        open_orders=len(paper.open_orders),
                        fills=len(result.fills),
                        balance_paise_and_shares=asdict(paper.balance),
                        digest=result.digest,
                        next_at=feed[paper.cursor].at if paper.cursor < len(feed) else None,
                    )
                ),
                end="",
            )
            return 0 if applied else 2
    except SQLAlchemyError:
        print("Paper database unavailable. Reopen and reconcile before retrying.", file=sys.stderr)
    except (ValueError, OSError, ArithmeticError, StaleWriter) as exc:
        print(f"Paper operation refused. {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
