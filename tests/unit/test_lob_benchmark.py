from benchmarks.lob import distribution, summary
from benchmarks.workload import generate
from src.lob.protocol import wire


def test_nearest_rank_and_batch_rate() -> None:
    samples = list(range(100, 0, -1))
    assert summary(samples, 50000) == {
        "p50_ns": 50,
        "p95_ns": 95,
        "p99_ns": 99,
        "batch_ns": 50000,
        "commands_per_second": 2000000,
    }
    assert distribution([4, 8, 2]) == {"p50_ns": 4, "p95_ns": 8, "p99_ns": 8}


def test_seeded_workload() -> None:
    commands = generate(12, 250)
    assert {c.op for c in commands} == {"A", "M", "C"}
    assert wire(commands) == wire(generate(12, 250))
    assert wire(commands) != wire(generate(13, 250))
