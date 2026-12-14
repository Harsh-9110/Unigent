"""Verify a sealed CSV snapshot, simulate, and persist only a completed result."""

import tomllib
from dataclasses import fields, replace
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.data.bundle import read_inputs, verify
from src.data.market import load
from src.data.records import DataError
from src.execution.exchange import Config
from src.strategy.interface import BuyAndHold, MovingAverage, Strategy

from .engine import run

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "configs/simulation.toml"


def simulate(folder: Path, store: Path, strategy_name: str, config: Path) -> Path:
    manifest = verify(folder)
    raw = read_inputs(folder / "raw")
    if {k: sha256(v).hexdigest() for k, v in raw.items()} != manifest["raw_sha256"]:
        raise DataError("input changed during verification")
    market = load(raw, manifest["policy"]["max_jump_bps"])
    settings = tomllib.loads(config.read_text(encoding="utf-8"))
    if set(settings) != {f.name for f in fields(Config)}:
        raise DataError("simulation config requires the exact fields in configs/simulation.toml")
    cfg = Config(**settings)
    strategy: Strategy
    if strategy_name == "ma":
        strategy = MovingAverage()
    elif strategy_name == "hold":
        strategy = BuyAndHold()
    else:
        raise DataError("unknown strategy")
    result = run(market, strategy, cfg, dataset=folder.name)
    result = replace(result, seed=manifest["seed"], source=manifest["source"])
    raw_result = result.encode()
    directory = store / "runs"
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / (sha256(raw_result).hexdigest() + ".json")
    if dest.exists():
        if dest.read_bytes() != raw_result:
            raise DataError("integrity error in existing result")
    else:
        with NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(raw_result)
        Path(tmp.name).replace(dest)
    s = result.curve[-1]
    print("Simulation | synthetic charges and next-session settlement | all amounts in paise")
    print(
        f"{strategy_name} | {len(result.orders)} orders | {len(result.fills)} fills | {sum(o.remaining > 0 for o in result.orders)} open"
    )
    print(f"cash {s.cash} | fees {s.fees} | equity {s.equity} | net P&L {s.equity - cfg.cash}")
    print(dest)
    return dest
