import json
import shutil
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import polars as pl
import pytest

from src.data.bundle import ingest, read_inputs, verify
from src.data.market import DataError, load
from src.data.signals import signal_history
from src.data.synthetic import generate

VALID = Path("examples/valid")


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    return shutil.copytree(VALID, tmp_path / "sample")


@pytest.mark.parametrize(
    "path", sorted(Path("examples/broken").glob("*.csv")), ids=lambda p: p.stem
)
def test_bad_file_is_not_published(sample: Path, path: Path, tmp_path: Path) -> None:
    shutil.copyfile(path, sample / "bars.csv")
    store = tmp_path / "store"
    with pytest.raises(DataError, match=path.stem):
        ingest(store, source=sample)
    assert not store.exists() or not list(store.iterdir())


def test_actions_and_rename_as_known_on_date(sample: Path) -> None:
    market = load(read_inputs(sample))
    assert [b.close for b in market.bars] == [10000, 5000, 2500, 2400]
    assert market.bars[0].close_at == datetime(2025, 1, 3, 10, tzinfo=UTC)
    assert [b.symbol for b in market.bars] == ["ALPHA", "ALPHA", "BETA", "BETA"]
    for i, price in enumerate([10000, 5000, 2500, 2400]):
        history = signal_history(market, "LAB1", market.bars[i].available_at)
        assert list(history.values()) == [Decimal(price)] * (i + 1)
    assert market.bars[0].close == 10000


def test_manifest_and_immutable_reimport(sample: Path, tmp_path: Path) -> None:
    before = read_inputs(sample)
    out = ingest(tmp_path / "out", source=sample)
    assert before == read_inputs(sample)
    manifest = json.loads((out / "manifest.json").read_bytes())
    for file, content in before.items():
        assert manifest["raw_sha256"][file] == sha256(content).hexdigest()
        assert (out / "raw" / file).read_bytes() == content
    df = pl.read_parquet(out / "bars.parquet")
    assert df["close"].to_list() == [10000, 5000, 2500, 2400]
    assert df["close_at"].dtype == pl.Datetime("us", "UTC")
    assert df["close"].dtype == pl.Int64
    assert pl.read_parquet(out / "actions.parquet").height == 3
    assert ingest(tmp_path / "out", source=sample) == out
    (out / "bars.parquet").write_bytes(b"corrupt")
    with pytest.raises(DataError, match="integrity"):
        verify(out)
    with pytest.raises(DataError, match="integrity"):
        ingest(tmp_path / "out", source=sample)


def test_reproducible_bundle(tmp_path: Path) -> None:
    first = ingest(tmp_path / "a", seed=7)
    second = ingest(tmp_path / "b", seed=7)
    assert first.name == second.name
    assert (first / "manifest.json").read_bytes() == (second / "manifest.json").read_bytes()
    assert first.name != ingest(tmp_path / "a", seed=8).name
    verify(second)
    assert len(load(generate(7)).bars) > 100


@pytest.mark.parametrize(
    ("file", "old", "new", "reason"),
    [
        ("actions", "2,1,", "2,0,", "ratio"),
        ("actions", "1.00", "30.00", "dividend"),
        ("actions", "b,LAB1", "a,LAB1", "duplicate"),
        ("actions", "2025-01-03T09:00:00Z", "2025-01-03T09:00:00", "timezone"),
        ("instruments", "BETA,EQ,2025-01-07", "BETA,EQ,2025-01-06", "overlap"),
        ("calendar", "2025-01-05,CLOSED,\n", "", "calendar_gap"),
        ("calendar", "11:00", "09:00", "availability"),
        ("bars", "session", "wrong", "header"),
        ("bars", "100,250", "NaN,250", "price"),
        ("bars", "100,250", "100,250,1", "columns"),
    ],
)
def test_reject_malformed(sample: Path, file: str, old: str, new: str, reason: str) -> None:
    inputs = read_inputs(sample)
    key = file + ".csv"
    inputs[key] = inputs[key].replace(old.encode(), new.encode())
    with pytest.raises(DataError, match=reason):
        load(inputs)


def test_no_actions_and_input_policy_hash(tmp_path: Path) -> None:
    source = tmp_path / "one"
    source.mkdir()
    for name, raw in read_inputs(VALID).items():
        count = 1 if name == "actions.csv" else 2
        (source / name).write_bytes(b"\n".join(raw.splitlines()[:count]) + b"\n")
    store = tmp_path / "store"
    folder = ingest(store, source=source)
    assert pl.read_parquet(folder / "actions.parquet").height == 0
    policy = tmp_path / "policy.toml"
    policy.write_text("max_jump_bps = 500\n")
    changed = ingest(store, source=source, config=policy)
    assert changed != folder
    assert verify(changed)["policy"] == {"max_jump_bps": 500}


@pytest.mark.parametrize("name", ["raw/bars.csv", "manifest.json", "actions.parquet"])
def test_detect_missing_or_modified_artifact(tmp_path: Path, name: str) -> None:
    folder = ingest(tmp_path / "store", source=VALID)
    path = folder / name
    if name == "actions.parquet":
        path.unlink()
    else:
        path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(DataError, match="integrity"):
        verify(folder)
