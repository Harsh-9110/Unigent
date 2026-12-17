"""Independent synthetic walk-forward trials. No broker or credentials required."""

import ctypes
import io
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
from multiprocessing import get_context
from pathlib import Path
from typing import Any

from src.data.bundle import ingest
from src.strategy.active import RULES

from .experiments import provenance
from .lab import compare
from .report import persist
from .result import encode
from .study import rupees

SEEDS = tuple(range(82000, 82024))
GIB = 1024**3


def capacity(cpus: int, available: int) -> int:
    return max(1, min(cpus, len(SEEDS), (available - GIB) // (GIB // 2)))


def memory() -> int:
    if sys.platform == "win32":

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("size", ctypes.c_uint32),
                ("load", ctypes.c_uint32),
                ("total", ctypes.c_uint64),
                ("available", ctypes.c_uint64),
                ("rest", ctypes.c_uint64 * 5),
            ]

        info = MemoryStatus()
        info.size = ctypes.sizeof(info)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
            return int(info.available)
    elif sys.platform == "linux":
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
        except (OSError, ValueError):
            pass
    return GIB


def trial(task: tuple[Path, int]) -> dict[str, Any]:
    base, seed = task
    store = base / str(seed)
    with redirect_stdout(io.StringIO()):
        report = compare(ingest(store, seed=seed, days=365, basket=True), store)
    return dict(report["metrics"])


def aggregate(trials: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    results = {}
    for name in ("hold", *RULES):
        nets = sorted(t[name]["1x"]["net_paise"] for t in trials)
        mid = len(nets) // 2

        def clean(t: dict[str, Any], rule: str = name) -> bool:
            for s in ("1x", "2x", "late"):
                r, h = t[rule][s], t["hold"][s]
                if r["net_paise"] <= 0 or (rule != "hold" and r["net_paise"] <= h["net_paise"]):
                    return False
                if any(
                    not x["fills"] or x["rejections"] or x["partial_orders"] or x["halts"]
                    for x in (r, h)
                ):
                    return False
            return True

        results[name] = dict(
            profitable=sum(n > 0 for n in nets),
            beats_hold=sum(
                t[name]["1x"]["net_paise"] > t["hold"]["1x"]["net_paise"] for t in trials
            ),
            clean_stress=sum(map(clean, trials)),
            median_paise=(nets[mid] + nets[(len(nets) - 1) // 2]) // 2,
            worst_paise=nets[0],
        )
    return results


def stress(root: Path) -> None:
    meta = provenance()
    base = root / (meta["code_sha256"][:12] + "-" + meta["commit"][:12])
    base.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(base).free < GIB:
        raise ValueError("stress needs at least 1 GiB of free disk space")
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    workers = capacity(cpus, memory())
    print(
        f"SIMULATED | {len(SEEDS)} synthetic trials | {workers} CPU workers | final fifth locked",
        flush=True,
    )
    os.environ["POLARS_MAX_THREADS"] = "1"
    rows = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        for row in pool.map(trial, [(base, i) for i in SEEDS]):
            rows.append(row)
            print(f"Completed {len(rows)}/{len(SEEDS)}", flush=True)
    table = aggregate(rows)
    path = persist(base / "summary", encode(dict(**meta, seeds=SEEDS, trials=rows, summary=table)))
    print("method       positive  beat hold  clean stress   median INR    worst INR")
    for name, r in table.items():
        wins = str(r["beats_hold"]) if name != "hold" else "-"
        print(
            f"{name:10}",
            str(r["profitable"]).rjust(8),
            wins.rjust(10),
            str(r["clean_stress"]).rjust(11),
            rupees(r["median_paise"]).rjust(13),
            rupees(r["worst_paise"]).rjust(12),
        )
    print(
        "Synthetic only. Clean stress requires positive net and benchmark outperformance at 1x, 2x and delayed 1x with fills and no partial orders, rejections or halts. Hold only needs positive net and execution checks."
    )
    print(path)
