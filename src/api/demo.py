"""Build two read-only fixtures from generated bars in an isolated store."""

from pathlib import Path
from tempfile import TemporaryDirectory

from src.backtest.result import encode

from .lab import Lab
from .view import MODE


def export(target: Path) -> None:
    with TemporaryDirectory() as folder:
        lab = Lab(Path(folder), None, 42)
        reports = [lab.get(row["id"]) for row in lab.runs()]
        if not reports or any(r["source"] != "synthetic" for r in reports):
            raise ValueError("only synthetic data may be exported")
        target.write_bytes(encode({"mode": MODE, "runs": reports}))


if __name__ == "__main__":
    export(Path("web/dist-demo/results.json"))
