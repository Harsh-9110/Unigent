import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from src.backtest.report import DEFAULT_CONFIG, simulate
from src.backtest.study import study, windows
from src.data.bundle import ingest
from src.execution.charges import Schedule


def test_temporal_partition() -> None:
    folds, cut = windows(71)
    assert len(folds) == 4 and cut == 56
    assert [i for left, right in folds for i in range(left, right)] == list(range(28, cut))
    with pytest.raises(ValueError):
        windows(30)


def test_walk_forward_registry_and_single_use(tmp_path: Path) -> None:
    folder = ingest(tmp_path, seed=90)
    with pytest.raises(ValueError, match="frozen"):
        study(folder, tmp_path, final=True)
    report = study(folder, tmp_path)
    assert report["locked"] and len(report["folds"]) == 4
    assert report["variants"] == 3
    assert report["additional_delay"]["strategy"]["sessions"] == 28
    assert report["additional_delay"]["benchmark"]["sessions"] == 28
    assert report["timing_sensitive"] == (
        report["additional_delay"]["excess_paise"] * report["comparison"]["1"]["excess_paise"] < 0
    )
    assert all(
        (tmp_path / "runs" / (entry["strategy"] + ".json")).exists()
        for fold in report["folds"]
        for entry in fold["runs"].values()
    )
    for fold in report["folds"]:
        assert fold["train_through"] < fold["start"] <= fold["end"] < report["test_start"]
        assert fold["choice"] in fold["training_scores"]
    for scale in ("0", "1", "2"):
        a = report["comparison"][scale]
        assert a["strategy"]["sessions"] == a["benchmark"]["sessions"] == 28
        assert a["excess_paise"] == a["strategy"]["net_paise"] - a["benchmark"]["net_paise"]
    assert report["comparison"]["0"]["strategy"]["fees_paise"] == 0
    assert report["comparison"]["0"]["benchmark"]["execution_drag_paise"] == 0
    with pytest.raises(ValueError, match="locked"):
        simulate(folder, tmp_path, "ma", DEFAULT_CONFIG)
    with pytest.raises(ValueError, match="locked"):
        study(folder, tmp_path, charges=replace(Schedule.read(), digest="changed"))
    assert study(folder, tmp_path) == report
    final = study(folder, tmp_path, final=True)
    assert final["comparison"]["1"]["strategy"]["sessions"] == 15
    assert final["folds"][0]["choice"] == report["frozen_choice"]
    with pytest.raises(ValueError, match="consumed"):
        study(folder, tmp_path, final=True)
    with pytest.raises(ValueError, match="consumed"):
        study(folder, tmp_path)
    with sqlite3.connect(tmp_path / "experiments.sqlite3") as db:
        saved = db.execute("SELECT kind, payload FROM events").fetchall()
    assert {"started", "finished", "failed", "locked", "frozen", "consumed"} <= {
        k for k, _ in saved
    }
    for kind, payload in saved:
        if kind == "started":
            assert {"commit", "dataset", "seed", "parameters"} <= json.loads(payload).keys()


def test_prior_full_run_disqualifies_holdout(tmp_path: Path) -> None:
    folder = ingest(tmp_path, seed=91)
    simulate(folder, tmp_path, "hold", DEFAULT_CONFIG)
    with pytest.raises(ValueError, match="exposed"):
        study(folder, tmp_path)


def test_holdout_sentinel_and_window_firewall(tmp_path: Path) -> None:
    from src.data.synthetic import generate

    prepared = generate(71)
    bars = prepared["bars.csv"].splitlines()
    first = study(ingest(tmp_path, seed=71), tmp_path)
    # Replace the final session's volume and both instruments' OHLC values
    # with the preceding close, safely within the price-quality threshold.
    for idx in [-2, -1]:
        old = bars[idx].split(b",")
        price = bars[idx - 2].split(b",")[-2]
        bars[idx] = b",".join(old[:3] + [price] * 4 + [b"0"])
    prepared["bars.csv"] = b"\n".join(bars) + b"\n"
    src = tmp_path / "alternative"
    src.mkdir()
    for name, content in prepared.items():
        (src / name).write_bytes(content)
    second = study(ingest(tmp_path, source=src), tmp_path)
    assert first["comparison"] == second["comparison"]
    assert first["refit_scores"] == second["refit_scores"]
    assert all(f["end"] < first["test_start"] for f in first["folds"])
    assert [f["choice"] for f in first["folds"]] == [f["choice"] for f in second["folds"]]


def test_registry_refuses_history_edits(tmp_path: Path) -> None:
    folder = ingest(tmp_path)
    simulate(folder, tmp_path, "hold", DEFAULT_CONFIG)
    with sqlite3.connect(tmp_path / "experiments.sqlite3") as db:
        with pytest.raises(sqlite3.IntegrityError, match="append only"):
            db.execute("DELETE FROM events")
