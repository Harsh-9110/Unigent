"""Predeclared validation only. Compare multiple hypotheses without opening the final fifth."""

from contextlib import closing
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from src.data.bundle import inputs, verify
from src.execution.charges import Schedule
from src.strategy.active import RULES, Active
from src.strategy.interface import Strategy

from .experiments import Registry
from .metrics import measure
from .report import DEFAULT_CONFIG, execute, persist, settings
from .result import encode
from .study import Basket, allocations, rupees, segment, windows

SCENARIOS = {"0x": (0, 0), "1x": (1, 0), "2x": (2, 0), "late": (1, 1)}


def compare(folder: Path, store: Path) -> dict[str, Any]:
    manifest = verify(folder)
    with (
        closing(Registry(store, folder, manifest)) as log,
        log.attempt({"study": "lab", "rules": RULES}) as record,
    ):
        cfg = settings(DEFAULT_CONFIG)
        rules = Schedule.read()
        market = inputs(folder, manifest)
        days = sorted({b.session for b in market.bars})
        if len(days) < 120:
            raise ValueError("lab needs at least 120 sessions")
        folds, cut = windows(len(days))
        rules.period(days[0])
        rules.period(days[-1])
        plan = {
            **log.meta,
            "study": "lab-v1",
            "rules": RULES,
            "scenarios": SCENARIOS,
            "charge_digest": rules.digest,
            "profile": rules.version,
            "config": asdict(cfg),
            "folds": folds,
            "test_start": days[cut],
            "test_end": days[-1],
            "selection": "no deployment, validation only",
            "benchmark": "85% equal-budget hold",
        }
        log.claim(plan, False)
        metrics: dict[str, dict[str, Any]] = {}
        for name in ("hold", *RULES):
            metrics[name] = {}
            for label, (multiple, lag) in SCENARIOS.items():
                runs = []
                for start, end in folds:
                    data = segment(market, days, start, end)
                    warm = segment(market, days, max(0, start - Active.lookback), start)
                    strategy: Strategy = (
                        Basket("hold", allocations(data, cfg))
                        if name == "hold"
                        else Active(name, cfg.cash)
                    )
                    runs.append(
                        execute(
                            log,
                            record["attempt"],
                            store,
                            data,
                            strategy,
                            replace(cfg, delay=cfg.delay + lag),
                            rules,
                            multiple,
                            "validation",
                            warm,
                        )
                    )
                metrics[name][label] = measure(runs)
        report = {"plan": plan, "metrics": metrics, "variants": len(RULES)}
        path = persist(store / "reports", encode(report))
        log.freeze("no-deployment", path.stem)
        record.update(report=path.stem, variants=len(RULES))
        print(
            "SIMULATED |",
            manifest["source"],
            "| 4 validation folds | final fifth locked |",
            rules.version,
        )
        print("Net INR | late = extra session at 1x | DD = maximum drawdown at 1x")
        print(
            "method          0x          1x          2x        late       DD%   fills  rejects  halts  partial"
        )
        for name, row in metrics.items():
            base = row["1x"]
            print(
                f"{name:10}",
                *(rupees(r["net_paise"]).rjust(11) for r in row.values()),
                base["drawdown_pct"],
                *(
                    str(base[k]).rjust(6)
                    for k in ("fills", "rejections", "halts", "partial_orders")
                ),
            )
        print("Validation only. Review incomplete trades. No automatic selection or orders.")
        if manifest["source"] != "synthetic":
            print(
                "Fixed selection may contain survivorship bias. Costs are a proxy, not a broker statement."
            )
        print(path)
        return report
