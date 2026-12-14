import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from src.backtest.study import study,windows
from src.backtest.report import DEFAULT_CONFIG,simulate
from src.data.bundle import ingest
from src.execution.charges import Schedule


def test_temporal_partition()->None:
    folds,cut=windows(71)
    assert len(folds)==4 and cut==56
    assert [i for left,right in folds for i in range(left,right)]==list(range(28,cut))
    with pytest.raises(ValueError):
        windows(30)


def test_walk_forward_registry_and_single_use(tmp_path:Path)->None:
    folder=ingest(tmp_path,seed=90)
    with pytest.raises(ValueError,match="frozen"):
        study(folder,tmp_path,final=True)
    report=study(folder,tmp_path)
    assert report["locked"] and len(report["folds"])==4
    assert report["variants"]==3
    for fold in report["folds"]:
        assert fold["train_through"]<fold["start"]<=fold["end"]<report["test_start"]
        assert fold["choice"] in fold["training_scores"]
    for scale in ("0","1","2"):
        a=report["comparison"][scale]
        assert a["strategy"]["sessions"]==a["benchmark"]["sessions"]==28
        assert a["excess_paise"]==a["strategy"]["net_paise"]-a["benchmark"]["net_paise"]
    assert report["comparison"]["0"]["strategy"]["fees_paise"]==0
    assert report["comparison"]["0"]["benchmark"]["execution_drag_paise"]==0
    with pytest.raises(ValueError,match="locked"):
        simulate(folder,tmp_path,"ma",DEFAULT_CONFIG)
    with pytest.raises(ValueError,match="locked"):
        study(folder,tmp_path,charges=replace(Schedule.read(),digest="changed"))
    assert study(folder,tmp_path)==report
    final=study(folder,tmp_path,final=True)
    assert final["comparison"]["1"]["strategy"]["sessions"]==15
    assert final["folds"][0]["choice"]==report["frozen_choice"]
    with pytest.raises(ValueError,match="consumed"):
        study(folder,tmp_path,final=True)
    with pytest.raises(ValueError,match="consumed"):
        study(folder,tmp_path)
    with sqlite3.connect(tmp_path/"experiments.sqlite3") as db:
        saved=db.execute("SELECT kind, payload FROM events").fetchall()
    assert {"started","finished","failed","locked","frozen","consumed"}<={k for k,_ in saved}
    for kind,payload in saved:
        if kind=="started":
            assert {"commit","dataset","seed","parameters"}<=json.loads(payload).keys()


def test_prior_full_run_disqualifies_holdout(tmp_path:Path)->None:
    folder=ingest(tmp_path,seed=91)
    simulate(folder,tmp_path,"hold",DEFAULT_CONFIG)
    with pytest.raises(ValueError,match="exposed"):
        study(folder,tmp_path)
