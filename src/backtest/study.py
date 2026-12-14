"""Expanding training windows with flat-start, non-overlapping forward evaluations."""

from contextlib import closing
from dataclasses import asdict, dataclass, replace
from datetime import date
from hashlib import sha256
from pathlib import Path
from typing import Any

from src.data.bundle import verify
from src.data.records import Market
from src.execution.charges import Schedule
from src.execution.exchange import Config
from src.strategy.interface import MovingAverage, View

from .experiments import Registry
from .metrics import measure
from .report import DEFAULT_CONFIG, execute, inputs, persist, settings
from .result import Result, encode

GRID = {"2/5": (2, 5), "3/10": (3, 10), "5/20": (5, 20)}
SCALES = (0, 1, 2)


def windows(n: int) -> tuple[list[tuple[int, int]], int]:
    """Half-open index pairs. The final fifth is never used for selection."""
    start = n * 2 // 5
    cut = n * 4 // 5
    if start < 25:
        raise ValueError("need at least 63 sessions for the predeclared study")
    boundaries = [start + (cut - start) * j // 4 for j in range(5)]
    return list(zip(boundaries[:-1], boundaries[1:], strict=True)), cut


def segment(m: Market, days: list[date], start: int, end: int) -> Market:
    allowed = set(days[start:end])
    return Market(
        tuple(b for b in m.bars if b.session in allowed),
        tuple(a for a in m.actions if a.ex_date in allowed),
    )


@dataclass(frozen=True)
class Basket:
    """Identical predetermined quantities for both arms, using the first visible close."""

    choice: str
    sizes: dict[str, int]
    lookback: int = 20

    def on_close(self, v: View) -> dict[str, int]:
        if self.choice == "hold":
            return self.sizes.copy() if v.step == 0 else {}
        flags = MovingAverage(*GRID[self.choice], shares=1).on_close(v)
        return {i: flag * self.sizes[i] for i, flag in flags.items() if i in self.sizes}


def allocations(m: Market, cfg: Config) -> dict[str, int]:
    prices = {b.instrument_id: b.close for b in m.bars if b.session == m.bars[0].session}
    # Divide 85% of starting cash equally, leaving a buffer for price protection.
    return {i: cfg.cash * 85 // (100 * len(prices) * price) for i, price in prices.items()}


def comparison(groups: dict[int, tuple[list[Result], list[Result]]]) -> dict[str, Any]:
    result = {}
    for scale, (strategy, benchmark) in groups.items():
        s, b = measure(strategy), measure(benchmark)
        result[str(scale)] = {
            "strategy": s,
            "benchmark": b,
            "excess_paise": s["net_paise"] - b["net_paise"],
        }
    return result


def study(
    folder: Path,
    store: Path,
    *,
    final: bool = False,
    config: Path = DEFAULT_CONFIG,
    charges: Schedule | None = None,
) -> dict[str, Any]:
    manifest = verify(folder)
    stage = "final" if final else "validation"
    with (
        closing(Registry(store, folder, manifest)) as log,
        log.attempt({"study": stage, "grid": GRID}) as record,
    ):
        cfg = settings(config)
        rules = charges or Schedule.read()
        market = inputs(folder, manifest)
        days = sorted({b.session for b in market.bars})
        folds, cut = windows(len(days))
        rules.period(days[0])
        rules.period(days[-1])
        plan = {
            **log.meta,
            "version": 1,
            "grid": GRID,
            "costs": SCALES,
            "charge_digest": rules.digest,
            "profile": rules.version,
            "config": asdict(cfg),
            "folds": folds,
            "test_start": days[cut],
            "test_end": days[-1],
            "selection": "highest 1x train P&L, grid order on ties",
            "benchmark": "equal-budget buy-and-hold, 85% allocation",
            "risk_free_annual": "0",
            "annual_sessions": 252,
            "stress_delay": cfg.delay + 1,
        }
        frozen = log.claim(plan, final)
        parent = record["attempt"]

        def select(end: int) -> tuple[str, dict[str, int]]:
            train = segment(market, days, 0, end)
            sizes = allocations(train, cfg)
            scores = {}
            for candidate in GRID:
                r = execute(
                    log, parent, store, train, Basket(candidate, sizes), cfg, rules, 1, "train"
                )
                scores[candidate] = r.curve[-1].equity - cfg.cash
            return max(scores, key=lambda k: scores[k]), scores

        groups: dict[int, tuple[list[Result], list[Result]]] = {n: ([], []) for n in SCALES}
        delayed: tuple[list[Result], list[Result]] = ([], [])
        details = []
        for start, end in [(cut, len(days))] if final else folds:
            choice, scores = (frozen, {}) if frozen else select(start)
            data = segment(market, days, start, end)
            warm = segment(market, days, max(0, start - 20), start)
            sizes = allocations(data, cfg)
            by_cost = {}
            for multiple, (ma, hold) in groups.items():
                for key, series in ((choice, ma), ("hold", hold)):
                    series.append(
                        execute(
                            log,
                            parent,
                            store,
                            data,
                            Basket(key, sizes),
                            cfg,
                            rules,
                            multiple,
                            stage,
                            warm,
                        )
                    )
                by_cost[str(multiple)] = {
                    "strategy": ma[-1].digest,
                    "benchmark": hold[-1].digest,
                    "strategy_paise": ma[-1].curve[-1].equity - cfg.cash,
                    "benchmark_paise": hold[-1].curve[-1].equity - cfg.cash,
                }
            for name, results in ((choice, delayed[0]), ("hold", delayed[1])):
                results.append(
                    execute(
                        log,
                        parent,
                        store,
                        data,
                        Basket(name, sizes),
                        replace(cfg, delay=cfg.delay + 1),
                        rules,
                        1,
                        stage + "-extra-delay",
                        warm,
                    )
                )
            by_cost["delayed"] = {
                "strategy": delayed[0][-1].digest,
                "benchmark": delayed[1][-1].digest,
            }
            details.append(
                {
                    "train_through": days[start - 1].isoformat(),
                    "start": days[start].isoformat(),
                    "end": days[end - 1].isoformat(),
                    "training_scores": scores,
                    "choice": choice,
                    "runs": by_cost,
                }
            )
        winner, refit = (frozen, {}) if frozen else select(cut)
        primary = comparison(groups)
        stress = comparison({1: delayed})["1"]
        report: dict[str, Any] = {
            "stage": stage,
            "plan": plan,
            "test_start": days[cut].isoformat(),
            "locked": not final,
            "folds": details,
            "variants": len(GRID),
            "frozen_choice": winner,
            "refit_scores": refit,
            "comparison": primary,
            "additional_delay": stress,
            "timing_sensitive": stress["excess_paise"] * primary["1"]["excess_paise"] < 0,
            "coverage": "Synthetic universe"
            if manifest["source"] == "synthetic"
            else "Historical membership and delistings unverified. Survivorship bias possible.",
        }
        payload = encode(report)
        digest = sha256(payload).hexdigest()
        if not final:
            log.freeze(winner, digest)
        path = persist(store / "reports", payload)
        record.update(report=path.stem, variants=len(GRID), choice=winner)
        print(
            f"{stage} | {len(details)} folds | {len(GRID)} MA variants | final test {'consumed' if final else 'locked'}"
        )
        print(
            "cost  strategy INR  benchmark INR  excess INR  strategy fees INR  execution drag INR"
        )
        for scale, row in report["comparison"].items():
            s = row["strategy"]
            figures = (
                s["net_paise"],
                row["benchmark"]["net_paise"],
                row["excess_paise"],
                s["fees_paise"],
                s["execution_drag_paise"],
            )
            print(scale + "x", *(rupees(x) for x in figures))
        print("Extra session at 1x | excess INR", rupees(stress["excess_paise"]))
        print(report["coverage"])
        print(path)
        return report


def rupees(paise: int) -> str:
    return ("-" if paise < 0 else "") + f"{abs(paise) // 100}.{abs(paise) % 100:02}"
