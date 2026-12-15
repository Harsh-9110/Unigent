"""Verified inputs, canonical run files and ordinary full-sample diagnostics."""

import tomllib
from contextlib import closing
from dataclasses import asdict, fields, replace
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from src.data.bundle import read_inputs, verify
from src.data.market import load
from src.data.records import DataError, Market
from src.execution.charges import Schedule
from src.execution.exchange import Config
from src.strategy.interface import BuyAndHold, MovingAverage, Strategy

from .engine import run
from .experiments import Registry
from .metrics import measure
from .result import Result

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "configs/simulation.toml"


def settings(config: Path) -> Config:
    values = tomllib.loads(config.read_text(encoding="utf-8"))
    if set(values) != {f.name for f in fields(Config)} - {"buy_fee", "sell_fee"}:
        raise DataError("simulation config requires the exact fields in configs/simulation.toml")
    return Config(**values)


def inputs(folder: Path, manifest: dict[str, Any]) -> Market:
    raw = read_inputs(folder / "raw")
    if {k: sha256(v).hexdigest() for k, v in raw.items()} != manifest["raw_sha256"]:
        raise DataError("input changed during verification")
    return load(raw, manifest["policy"]["max_jump_bps"])


def persist(directory: Path, payload: bytes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / (sha256(payload).hexdigest() + ".json")
    if dest.exists():
        if dest.read_bytes() != payload:
            raise DataError("integrity error in existing result")
    else:
        with NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(payload)
        Path(tmp.name).replace(dest)
    return dest


def execute(
    log: Registry,
    parent: int,
    store: Path,
    market: Market,
    strategy: Strategy,
    cfg: Config,
    charges: Schedule,
    multiple: int,
    stage: str,
    warm: Market | None = None,
) -> Result:
    params = {
        "stage": stage,
        "strategy": type(strategy).__name__,
        "params": vars(strategy),
        "config": asdict(cfg),
        "charges": charges.digest,
        "multiple": multiple,
        "start": market.bars[0].session,
        "end": market.bars[-1].session,
    }
    with log.attempt(params, parent) as record:
        result = run(
            market,
            strategy,
            cfg,
            dataset=log.meta["dataset"],
            charges=charges,
            multiple=multiple,
            warmup=warm,
        )
        if stage != "full" and any(
            e.kind == "HALT" and e.data.get("reason") == "STALE" for e in result.events
        ):
            raise DataError("stale market data invalidates research")
        result = replace(result, seed=log.meta["seed"], source=log.meta["source"])
        result = replace(result, metrics=measure([result]))
        dest = persist(store / "runs", result.encode())
        record.update(digest=dest.stem, metrics=result.metrics)
        return result


def simulate(
    folder: Path,
    store: Path,
    strategy_name: str,
    config: Path,
    *,
    multiple: int = 1,
    charges: Schedule | None = None,
) -> Path:
    manifest = verify(folder)
    with (
        closing(Registry(store, folder, manifest)) as log,
        log.attempt({"study": "full", "strategy": strategy_name, "multiple": multiple}) as record,
    ):
        log.expose()
        market = inputs(folder, manifest)
        cfg = settings(config)
        strategy: Strategy
        if strategy_name == "ma":
            strategy = MovingAverage()
        elif strategy_name == "hold":
            strategy = BuyAndHold()
        else:
            raise DataError("unknown strategy")
        result = execute(
            log,
            record["attempt"],
            store,
            market,
            strategy,
            cfg,
            charges or Schedule.read(),
            multiple,
            "full",
        )
        dest = store / "runs" / (result.digest + ".json")
        record.update(digest=dest.stem, metrics=result.metrics)
        s = result.curve[-1]
        print(f"Full-sample diagnostic | estimated NSE delivery charges {multiple}x | paise")
        print(
            f"{strategy_name} | {len(result.orders)} orders | {len(result.fills)} fills | {sum(o.remaining > 0 for o in result.orders)} open"
        )
        print(f"cash {s.cash} | fees {s.fees} | equity {s.equity} | net P&L {s.equity - cfg.cash}")
        print("Metrics", result.metrics)
        print(dest)
        return dest
