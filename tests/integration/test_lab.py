from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from src.backtest.engine import run
from src.backtest.experiments import Registry
from src.backtest.lab import compare
from src.backtest.report import DEFAULT_CONFIG, settings
from src.backtest.study import segment, windows
from src.data.bundle import ingest, inputs, verify
from src.strategy.active import RULES, Active


def test_lab_preserves_holdout_and_runs_every_variant(tmp_path: Path) -> None:
    folder = ingest(tmp_path, seed=71, days=185, basket=True)
    report = compare(folder, tmp_path)
    manifest = verify(folder)
    market = inputs(folder, manifest)
    days = sorted({b.session for b in market.bars})
    folds, cut = windows(len(days))
    assert report["plan"]["test_start"] == days[cut]
    assert set(report["metrics"]) == set(RULES) | {"hold"}
    for row in report["metrics"].values():
        assert set(row) == {"0x", "1x", "2x", "late"}
        assert row["0x"]["fees_paise"] == 0
        assert row["1x"]["sessions"] == cut - folds[0][0]
    assert report["metrics"]["hold"]["1x"]["fees_paise"] > 0
    with closing(Registry(tmp_path, folder, manifest)) as log:
        assert log.last("frozen") and not log.last("consumed")
        with pytest.raises(ValueError, match="locked"):
            log.expose()
    cfg = settings(DEFAULT_CONFIG)
    prefix = segment(market, days, 0, cut)
    changed = replace(
        market,
        bars=tuple(replace(b, close=b.high) if b.session >= days[cut] else b for b in market.bars),
    )
    for rule in RULES:
        a = run(prefix, Active(rule, cfg.cash), cfg)
        b = run(changed, Active(rule, cfg.cash), cfg)
        assert a.events == b.events[: len(a.events)]
