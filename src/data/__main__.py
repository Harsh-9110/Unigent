"""Local data commands. Nothing here places orders."""

import argparse
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

import duckdb

from src.backtest.experiments import Registry
from src.backtest.report import DEFAULT_CONFIG, simulate
from src.backtest.study import study

from .bundle import ingest, read_inputs, verify
from .market import load
from .records import DataError, instant
from .signals import signal_history


def inspect(folder: Path, as_of: datetime | None, instrument: str | None) -> None:
    manifest = verify(folder)
    if as_of and instrument:
        market = load(read_inputs(folder / "raw"), manifest["policy"]["max_jump_bps"])
        prices = signal_history(market, instrument, as_of)
        if not prices:
            raise DataError("no published history for instrument at cutoff")
        print("session adjusted_close_paise")
        for day, price in prices.items():
            print(day, price)
        return
    with duckdb.connect(":memory:") as db:
        rows = db.execute(
            """
        SELECT instrument_id, min(session), max(session), count(*), sum(volume)
        FROM read_parquet(?) GROUP BY instrument_id ORDER BY instrument_id
        """,
            [str(folder / "bars.parquet")],
        ).fetchall()
    print("instrument first_session last_session bars volume")
    for row in rows:
        print(*row)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("ingest", "inspect", "verify", "backtest", "research", "final")
    )
    parser.add_argument(
        "--input", default="", help="private CSV folder, blank generates synthetic data"
    )
    parser.add_argument("--store", type=Path, default=Path("artifacts/datasets"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--cost", type=int, choices=(0, 1, 2), default=1)
    parser.add_argument("--bundle", type=Path, help="existing verified dataset")
    parser.add_argument("--as-of", type=instant)
    parser.add_argument("--instrument")
    parser.add_argument("--strategy", choices=("hold", "ma"), default="ma")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    args = parser.parse_args()
    if (args.command == "verify" and not args.bundle) or (
        args.bundle and (args.input or args.command == "ingest")
    ):
        parser.error("verify requires --bundle, which cannot accompany input or ingest")
    if bool(args.as_of) != bool(args.instrument) or (args.as_of and args.command != "inspect"):
        parser.error("use --as-of and --instrument together with inspect")
    research = args.command in {"research", "final"}
    if args.seed is None:
        args.seed = 314159 if research else 42
    try:
        folder = args.bundle or ingest(
            args.store,
            source=Path(args.input) if args.input else None,
            seed=args.seed,
            days=500 if research else 100,
        )
        m = verify(folder)
        if not args.as_of:
            print(f"{m['source']} | {m['bars']} bars | {m['actions']} actions | {folder}")
        if args.command == "inspect":
            with closing(Registry(args.store, folder, m)) as registry:
                registry.expose()
            inspect(folder, args.as_of, args.instrument)
        if args.command == "backtest":
            simulate(folder, args.store, args.strategy, args.config, multiple=args.cost)
        if research:
            study(folder, args.store, config=args.config, final=args.command == "final")
    except (OSError, ValueError, duckdb.Error) as error:
        print(f"Rejected: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
