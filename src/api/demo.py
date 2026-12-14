"""Produce one offline, read-only HTML file from an isolated synthetic run."""

from pathlib import Path
from tempfile import TemporaryDirectory

from src.backtest.result import encode

from .lab import Lab
from .view import MODE


def fixtures() -> str:
    with TemporaryDirectory() as folder:
        lab = Lab(Path(folder), None, 42)
        reports = [lab.get(row["id"]) for row in lab.runs()]
        if not reports or any(r["source"] != "synthetic" for r in reports):
            raise ValueError("only synthetic data may be exported")
        return encode({"mode": MODE, "runs": reports}).decode().replace("<", r"\u003c")


def export(directory: Path) -> None:
    # Only read the two compiled entry assets. Never copy a local store or env.
    index = directory / "index.html"
    html = index.read_text(encoding="utf-8")
    for extension in ("js", "css"):
        (asset,) = (directory / "assets").glob(f"index-*.{extension}")
        content = asset.read_text(encoding="utf-8")
        (line,) = (line for line in html.splitlines() if f'./assets/{asset.name}"' in line)
        if extension == "js":
            if any(x in content for x in ("/api/", "X-Session", "WebSocket", "</script")):
                raise ValueError("unsafe demo entry")
            inline = f'<script type="module">{content}</script>'
        else:
            inline = f"<style>{content}</style>"
        html = html.replace(line, inline)
    payload = fixtures()
    html = html.replace(
        '<div id="root">',
        f'<script id="simulated-results" type="application/json">{payload}</script><div id="root">',
    )
    index.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    export(Path("web/dist-demo"))
