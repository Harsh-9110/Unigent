"""Require identical replies, ordered trades and final queues before timing."""

import argparse
import json
import os
import platform
import subprocess
import sys
from collections import Counter
from hashlib import sha256
from itertools import zip_longest
from pathlib import Path
from typing import Any

from src.lob.protocol import replay, wire

from .workload import generate

OUT = Path("artifacts/lob")
NATIVE = "artifacts/bin/lob"
type Data = dict[str, Any]


def distribution(values: list[int]) -> dict[str, int]:
    ordered = sorted(values)
    return {f"p{p}_ns": ordered[(p * len(ordered) + 99) // 100 - 1] for p in (50, 95, 99)}


def summary(samples: list[int], elapsed: int) -> dict[str, int]:
    return dict(
        distribution(samples), batch_ns=elapsed, commands_per_second=len(samples) * 10**9 // elapsed
    )


def check(seed: int, count: int) -> tuple[bytes, Data]:
    commands = generate(seed, count)
    tape = wire(commands)
    expected = replay(commands)
    actual = subprocess.check_output([NATIVE], input=tape)
    if expected != actual:
        (OUT / "failure.txt").write_bytes(tape)
        for row, (a, b) in enumerate(
            zip_longest(expected.splitlines(True), actual.splitlines(True)), 1
        ):
            if a != b:
                raise RuntimeError(f"seed {seed}, output line {row}: Python {a!r}, C++ {b!r}")
        raise RuntimeError("transcript mismatch")
    trades = b"".join(line for line in expected.splitlines(True) if line.startswith(b"T "))
    proof = dict(
        seed=seed,
        operations=dict(Counter(c.op for c in commands)),
        trades=trades.count(b"\n"),
        resting=expected.count(b"\nS "),
        input_sha256=sha256(tape).hexdigest(),
        trades_sha256=sha256(trades).hexdigest(),
        transcript_sha256=sha256(expected).hexdigest(),
    )
    print(f"seed {seed}: exact parity, {count} commands, {proof['trades']} trades", flush=True)
    return tape, proof


def measure(tape: bytes, proof: Data, program: list[str]) -> tuple[int, list[int]]:
    raw = subprocess.check_output(program, input=tape)
    elapsed, trades, *samples = map(int, raw.split())
    if (
        elapsed <= 0
        or trades != proof["trades"]
        or len(samples) != sum(proof["operations"].values())
        or min(samples) < 0
    ):
        raise RuntimeError("invalid timing output")
    return elapsed, samples


def hardware() -> Data:
    affinity = None
    if hasattr(os, "sched_getaffinity") and hasattr(os, "sched_setaffinity"):
        try:
            os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
            affinity = sorted(os.sched_getaffinity(0))
        except OSError:
            pass
    cpu = platform.processor()
    path = Path("/proc/cpuinfo")
    if path.exists():
        cpu = next(
            (
                s.split(":", 1)[1].strip()
                for s in path.read_text().splitlines()
                if s.startswith("model name")
            ),
            cpu,
        )
    return dict(
        cpu=cpu,
        os=platform.system(),
        kernel=platform.release(),
        machine=platform.machine(),
        visible_cpus=os.cpu_count(),
        affinity=affinity,
        python=platform.python_version(),
        interpreter=platform.python_implementation(),
    )


def fingerprint() -> str:
    paths = [
        Path("Makefile"),
        *sorted(Path("src/lob").glob("*.py")),
        *sorted(Path("native/lob").glob("*.*pp")),
        *sorted(Path("benchmarks").glob("*.py")),
    ]
    return sha256(
        b"".join(p.as_posix().encode() + b"\0" + p.read_bytes() + b"\0" for p in paths)
    ).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--seeds", type=int, nargs="+", required=True)
    parser.add_argument("--compiler", required=True)
    parser.add_argument("--flags", required=True)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.count <= 0 or len(args.seeds) != len(set(args.seeds)):
        parser.error("expected a positive count and distinct seeds")
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / ("parity.json" if args.verify_only else "results.json")
    target.unlink(missing_ok=True)
    compiler = subprocess.check_output([args.compiler, "--version"], text=True).splitlines()[0]
    report: Data = dict(
        hardware=hardware(),
        compiler=compiler,
        flags=args.flags,
        source_sha256=fingerprint(),
        count_per_seed=args.count,
    )
    verified = [check(seed, args.count) for seed in args.seeds]
    report["trials"] = [proof for _, proof in verified]
    report["total_trades"] = sum(row["trades"] for row in report["trials"])
    if not args.verify_only:
        programs = {
            "python": [sys.executable, "-m", "benchmarks.worker"],
            "cpp": [NATIVE, "--measure"],
        }
        pooled: dict[str, list[int]] = {k: [] for k in programs}
        times: Counter[str] = Counter()
        for i, (tape, trial) in enumerate(verified):
            order = list(programs)[:: (-1 if i % 2 else 1)]
            trial["order"] = order
            for name in order:
                elapsed, samples = measure(tape, trial, programs[name])
                trial[name] = summary(samples, elapsed)
                times[name] += elapsed
                pooled[name].extend(samples)
        report["pooled"] = {k: summary(v, times[k]) for k, v in pooled.items()}
        print(json.dumps(report["pooled"], indent=2))
    target.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
