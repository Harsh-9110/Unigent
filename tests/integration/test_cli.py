import json
import os
import subprocess
import sys
from hashlib import sha256
from pathlib import Path


def invoke(*args: str, tz: str = "UTC") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "src.data", *args],
        text=True,
        capture_output=True,
        env={**os.environ, "TZ": tz},
        check=False,
    )


def test_process_replay_and_backtest(tmp_path: Path) -> None:
    a = invoke("ingest", "--store", str(tmp_path / "a"))
    b = invoke("ingest", "--store", str(tmp_path / "b"), tz="America/New_York")
    assert a.returncode == b.returncode == 0, (a.stderr, b.stderr)
    out = next((tmp_path / "a").iterdir())
    assert out.name == next((tmp_path / "b").iterdir()).name
    assert invoke("verify", "--bundle", str(out)).returncode == 0
    result = invoke("backtest", "--store", str(tmp_path / "a"))
    assert result.returncode == 0, result.stderr
    repeat = invoke("backtest", "--store", str(tmp_path / "b"), tz="Asia/Kolkata")
    assert repeat.returncode == 0, repeat.stderr
    output = next((tmp_path / "a" / "runs").glob("*.json"))
    assert output.read_bytes() == (tmp_path / "b" / "runs" / output.name).read_bytes()
    data = json.loads(output.read_bytes())
    assert data["dataset"] == out.name and data["seed"] == 42
    assert sha256(output.read_bytes()).hexdigest() == output.stem
    assert output.stem in result.stdout and output.stem in repeat.stdout


def test_cutoff_hides_future_summary_and_cli_rejects_absent_inputs(tmp_path: Path) -> None:
    args = ["--store", str(tmp_path / "out")]
    result = invoke(
        "inspect",
        "--input",
        "examples/valid",
        *args,
        "--as-of",
        "2025-01-06T11:00:00Z",
        "--instrument",
        "LAB1",
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "session adjusted_close_paise",
        "2025-01-03 5000",
        "2025-01-06 5000",
    ]
    failure = invoke("ingest", "--input", str(tmp_path / "absent"), *args)
    assert failure.returncode == 1 and "Rejected" in failure.stderr


def test_paper_cli_recovers_and_cancels_hold(tmp_path: Path) -> None:
    def call(*args: str, code: int = 0) -> dict[str, object]:
        env = os.environ.copy()
        env.pop("UNIGENT_PAPER_DB", None)
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "src.paper",
                "--store",
                str(tmp_path),
                "--strategy",
                "hold",
                *args,
            ],
            text=True,
            capture_output=True,
            env=env,
            check=False,
        )
        assert proc.returncode == code, (proc.stderr, proc.stdout)
        return dict(json.loads(proc.stdout))

    start = call("run", "--count", "1")
    assert start["open_orders"] == 2
    stopped = call("kill", "--command-id", "manual")
    assert stopped["open_orders"] == 0 and stopped["halt"] == "KILL"
    assert call("run", code=2)["digest"] == stopped["digest"]
    assert call("step")["fills"] == 0
    resumed = call("reset", "--command-id", "review")
    assert resumed["halt"] == ""
    assert call("reconcile")["digest"] == resumed["digest"]
