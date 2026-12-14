"""Generate two synthetic runs and package a browser-only, offline release."""

import base64
from hashlib import sha256
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from src.backtest.result import encode

from .lab import Lab
from .public import MARKER, PUBLIC
from .view import MODE


def fixtures() -> str:
    with TemporaryDirectory() as folder:
        lab = Lab(Path(folder), None, 42)
        reports = [lab.get(row["id"]) for row in lab.runs()]
        if (
            len(reports) != 2
            or {r["strategy"] for r in reports} != {"MovingAverage", "BuyAndHold"}
            or any(
                r["mode"] != MODE or r["seed"] != 42 or r["source"] != "synthetic" or r["cost"] != 1
                for r in reports
            )
        ):
            raise ValueError("only the two synthetic baseline runs may be exported")
        return encode({"mode": MODE, "runs": reports}).decode().replace("<", r"\u003c")


def notices() -> str:
    modules = PUBLIC.parents[1] / "node_modules"
    packages = ("react", "react-dom", "scheduler", "lucide-react", "@fontsource-variable/inter")
    licenses = "\n".join(
        pkg + "\n" + (modules / pkg / "LICENSE").read_text(encoding="utf-8") for pkg in packages
    )
    return '<template id="third-party-notices">' + escape(licenses) + "</template>"


def export(directory: Path) -> None:
    index = directory / "index.html"
    html = index.read_text(encoding="utf-8")
    assets = directory / "assets"
    (js,) = assets.glob("index-*.js")
    (css,) = assets.glob("index-*.css")
    if set(assets.iterdir()) != {js, css} or set(directory.iterdir()) != {index, assets}:
        raise ValueError("Unexpected files in demo build")
    script = js.read_text(encoding="utf-8")
    style = css.read_text(encoding="utf-8")
    blocked = (
        "/api/",
        "X-Session",
        "WebSocket",
        "fetch(",
        "XMLHttpRequest",
        "</script",
        "Run backtest",
        "Kill switch",
        "private_csv",
        "127.0.0.1",
        "localhost",
        "UNIGENT_PAPER_DB",
    )
    if any(t in script for t in blocked) or "</style" in style:
        raise ValueError("Unsafe demo entry")
    digest = base64.b64encode(sha256(script.encode()).digest()).decode()
    policy = f"default-src 'none'; connect-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'"
    for asset, body in [
        (js, f'<script type="module">{script}</script>'),
        (css, f"<style>{style}</style>"),
    ]:
        (line,) = (line for line in html.splitlines() if f'./assets/{asset.name}"' in line)
        html = html.replace(line, body)
    html = html.replace(
        "<head>",
        f'<head>\n    {MARKER}\n    <meta http-equiv="Content-Security-Policy" content="{policy}">',
    )
    html = html.replace(
        '<div id="root">',
        f'{notices()}<script id="simulated-results" type="application/json">{fixtures()}</script><div id="root">',
    )
    if MARKER not in html or 'id="simulated-results"' not in html:
        raise ValueError("missing demo markers")
    index.write_bytes(html.encode())
    js.unlink()
    css.unlink()
    assets.rmdir()
    print("SIMULATED · synthetic · read-only", sha256(index.read_bytes()).hexdigest())


if __name__ == "__main__":
    export(PUBLIC.parent)
