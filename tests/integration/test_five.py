"""Synthetic inputs only. Exercise the same entry point used on Windows."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

import pytest

from src.backtest.report import DEFAULT_CONFIG, simulate
from src.data.five import convert, initialize, research
from src.data.records import HEADERS, UDIFF, DataError
from src.data.synthetic import generate


@pytest.fixture
def source(tmp_path: Path) -> Path:
    root = tmp_path / "private data" / "nse-five"
    initialize(root)
    files = generate(42)
    for name, content in files.items():
        if name != "bars.csv":
            (root / name).write_bytes(content)
    with (root / "instruments.csv").open("a") as f:
        for i in range(3, 6):
            f.write(f"LAB{i},TEST{i},EQ,2025-01-01,2025-04-10\n")
    prices = files["bars.csv"].decode().splitlines()[1:]
    expanded = [
        line.replace("GAMMA", f"TEST{i}") for line in prices if "GAMMA" in line for i in range(3, 6)
    ]
    raw = (
        ",".join(UDIFF) + ",Other\n" + "\n".join(x + ",ignore" for x in reversed(prices + expanded))
    )
    with ZipFile(root / "prices" / "daily.zip", "w") as z:
        z.writestr("nested/daily.csv", raw + "\n2025-01-01,OTHER,EQ,1,1,1,1,10,x\n")
    return root


def test_windows_validation_first(
    source: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    initialize(source)
    store = tmp_path / "store"
    research(source, store)
    text = capsys.readouterr().out
    assert "SIMULATED" in text and "final test locked" in text and "buy-and-hold" in text
    report = json.loads(next((store / "reports").glob("*.json")).read_text())
    assert report["locked"] and report["stage"] == "validation"
    assert set(report["comparison"]) == {"0", "1", "2"}
    assert all(f["end"] < report["test_start"] for f in report["folds"])
    folder = store / report["plan"]["dataset"]
    manifest = json.loads((folder / "manifest.json").read_text())
    assert (manifest["source"], manifest["bars"], manifest["actions"]) == ("private_csv", 355, 3)
    with closing(sqlite3.connect(store / "experiments.sqlite3")) as db:
        kinds = [x[0] for x in db.execute("SELECT kind FROM events ORDER BY id")]
    assert "frozen" in kinds and not {"consumed", "exposed"}.intersection(kinds)
    with pytest.raises(ValueError, match="locked"):
        simulate(folder, store, "hold", DEFAULT_CONFIG)


def test_historical_export(source: Path) -> None:
    prices = source / "prices"
    with ZipFile(prices / "daily.zip") as z:
        lines = z.read("nested/daily.csv").decode().splitlines()
    (prices / "daily.zip").unlink()
    lines[0] = "Date ,Symbol,series,OPEN,HIGH,LOW,close,VOLUME,Other"
    lines = [x for x in lines if not x.startswith("2025-01-01,ALPHA,")]
    lines.append('01-Jan-2025,ALPHA, EQ ,"1,100.00","1,150",990,"1,050","1,23,456",extra')
    (prices / "export.csv").write_text("\n".join(lines))
    assert b"2025-01-01,ALPHA,EQ,1100.00,1150,990,1050,123456" in convert(source)["bars.csv"]


@pytest.mark.parametrize(
    ("problem", "reason"),
    [
        ("partial", "five"),
        ("duplicate", "duplicate"),
        ("missing", "missing_session"),
        ("corrupt", "ZIP"),
        ("precision", "precision"),
        ("closed", "closed"),
    ],
)
def test_refuse_bad_inputs(source: Path, tmp_path: Path, problem: str, reason: str) -> None:
    prices = source / "prices"
    extra = prices / "more.csv"
    if problem == "partial":
        symbols = source / "instruments.csv"
        symbols.write_text("\n".join(symbols.read_text().splitlines()[:-1]))
    elif problem == "corrupt":
        (prices / "bad.zip").write_bytes(b"broken")
    elif problem == "missing":
        (prices / "daily.zip").unlink()
        extra.write_text(HEADERS["bars.csv"] + "\n2025-01-01,ALPHA,EQ,1,1,1,1,1\n")
    else:
        d = "2025-01-04" if problem == "closed" else "2025-01-01"
        value = "1.001" if problem == "precision" else "1"
        extra.write_text(HEADERS["bars.csv"] + f"\n{d},ALPHA,EQ,{value},2,1,1,1\n")
    store = tmp_path / "store"
    with pytest.raises(DataError, match=reason):
        research(source, store)
    assert not (store / "experiments.sqlite3").exists()


def test_calendar_scaffold_never_invents_sessions_or_overwrites_inputs(tmp_path: Path) -> None:
    from datetime import date

    root = tmp_path / "private"
    initialize(root, date(2025, 1, 3), date(2025, 1, 5))
    calendar = root / "calendar.csv"
    assert calendar.read_text().splitlines() == [
        HEADERS["calendar.csv"],
        "2025-01-03,,",
        "2025-01-04,,",
        "2025-01-05,,",
    ]
    initialize(root, date(2025, 1, 1), date(2025, 1, 7))
    assert len(calendar.read_text().splitlines()) == 4
    with pytest.raises(DataError, match="invalid close"):
        convert(root)


def test_offline_cli(source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    from src.data import five

    monkeypatch.setattr(five, "ROOT", tmp_path)
    source.parent.rename(tmp_path / "private")
    monkeypatch.setattr(sys, "argv", ["five", "run"])
    with pytest.raises(SystemExit) as exc:
        five.main()
    assert exc.value.code == 2
    assert not (tmp_path / "artifacts").exists()
    monkeypatch.setattr(sys, "argv", ["five", "run", "--actions-checked"])
    five.main()
    assert len(list((tmp_path / "artifacts/datasets/reports").glob("*.json"))) == 1
