"""Content-addressed, locally published bundles. No network or wall-clock metadata."""

import json
import shutil
import tempfile
import tomllib
from dataclasses import asdict
from hashlib import file_digest, sha256
from pathlib import Path
from typing import Any

import polars as pl

from .market import load
from .records import HEADERS, DataError, Inputs, Market
from .synthetic import basket_market, generate

CONFIG = Path(__file__).resolve().parents[2] / "configs/validation.toml"
OUTPUTS = ("bars.parquet", "actions.parquet")
TS = pl.Datetime("us", "UTC")


def read_inputs(source: Path) -> Inputs:
    try:
        return {name: (source / name).read_bytes() for name in HEADERS}
    except OSError as e:
        raise DataError(f"cannot read CSV bundle: {e}") from e


def canonical(obj: object) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def write_tables(folder: Path, market: Market) -> None:
    bars = pl.DataFrame(
        [asdict(b) for b in market.bars],
        schema={
            "session": pl.Date,
            "instrument_id": pl.String,
            "symbol": pl.String,
            "series": pl.String,
            "close_at": TS,
            "available_at": TS,
            "open": pl.Int64,
            "high": pl.Int64,
            "low": pl.Int64,
            "close": pl.Int64,
            "volume": pl.Int64,
        },
    )
    actions = pl.DataFrame(
        [asdict(a) for a in market.actions],
        schema={
            "action_id": pl.String,
            "instrument_id": pl.String,
            "kind": pl.String,
            "ex_date": pl.Date,
            "known_at": TS,
            "numerator": pl.Int64,
            "denominator": pl.Int64,
            "cash_paise": pl.Int64,
            "previous_close": pl.Int64,
        },
    )
    for name, table in zip(OUTPUTS, (bars, actions), strict=True):
        table.write_parquet(folder / name, compression="zstd", row_group_size=65536)


def inputs(folder: Path, manifest: dict[str, Any]) -> Market:
    raw = read_inputs(folder / "raw")
    if {k: sha256(v).hexdigest() for k, v in raw.items()} != manifest["raw_sha256"]:
        raise DataError("input changed during verification")
    return load(raw, manifest["policy"]["max_jump_bps"])


def verify(folder: Path) -> dict[str, Any]:
    try:
        data = (folder / "manifest.json").read_bytes()
        if sha256(data).hexdigest() != folder.name:
            raise DataError("integrity error: manifest digest differs from directory name")
        manifest: dict[str, Any] = json.loads(data)
        for group, root, names in (
            ("raw_sha256", folder / "raw", tuple(HEADERS)),
            ("output_sha256", folder, OUTPUTS),
        ):
            if set(manifest[group]) != set(names):
                raise DataError("integrity error: unexpected inventory")
            for name in names:
                if digest(root / name) != manifest[group][name]:
                    raise DataError(f"integrity error: {name}")
        return manifest
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as e:
        raise DataError(f"integrity error: {e}") from e


def ingest(
    store: Path,
    *,
    source: Path | None = None,
    seed: int = 42,
    config: Path = CONFIG,
    days: int = 100,
    basket: bool = False,
) -> Path:
    if basket and source:
        raise DataError("synthetic basket requires no source")
    files = read_inputs(source) if source else (basket_market if basket else generate)(seed, days)
    cfg = config.read_bytes()
    policy = tomllib.loads(cfg.decode())
    if set(policy) != {"max_jump_bps"}:
        raise DataError("expected max_jump_bps policy only")
    market = load(files, policy["max_jump_bps"])
    store.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(dir=store, prefix=".staging-"))
    try:
        (stage / "raw").mkdir()
        for name, content in files.items():
            (stage / "raw" / name).write_bytes(content)
        write_tables(stage, market)
        manifest = {
            "schema": 1,
            "importer": "unigent-csv-v1",
            "polars": pl.__version__,
            "importer_sha256": sha256(
                canonical({file.name: digest(file) for file in Path(__file__).parent.glob("*.py")})
            ).hexdigest(),
            "source": "private_csv" if source else "synthetic",
            "seed": None if source else seed,
            "currency": "INR",
            "unit": "paise",
            "calendar_zone": "Asia/Kolkata",
            "timestamp_zone": "UTC",
            "policy": policy,
            "policy_sha256": sha256(cfg).hexdigest(),
            "raw_sha256": {n: sha256(raw).hexdigest() for n, raw in files.items()},
            "output_sha256": {n: digest(stage / n) for n in OUTPUTS},
            "first_session": market.bars[0].session.isoformat(),
            "last_session": market.bars[-1].session.isoformat(),
            "instruments": len({b.instrument_id for b in market.bars}),
            "bars": len(market.bars),
            "actions": len(market.actions),
        }
        payload = canonical(manifest)
        (stage / "manifest.json").write_bytes(payload)
        final = store / sha256(payload).hexdigest()
        if not final.exists():
            try:
                stage.rename(final)
            except OSError:
                if not final.exists():
                    raise
        verify(final)
        return final
    finally:
        if stage.exists():
            shutil.rmtree(stage)
