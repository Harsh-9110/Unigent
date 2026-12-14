"""Local static preview with no application services or mutable routes."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

PUBLIC = Path(__file__).resolve().parents[2] / "web/dist-demo/index.html"
MARKER = '<meta name="unigent-mode" content="SIMULATED">'


def demo_mode() -> bool:
    setting = os.getenv("DEMO_MODE", "0").strip().lower()
    if setting in {"0", "false", "no", "off"}:
        return False
    if setting in {"1", "true", "yes", "on"}:
        return True
    raise ValueError("Invalid DEMO_MODE. Use 0 or 1.")


def read_only(page: Path) -> FastAPI:
    data = page.read_bytes()
    if MARKER.encode() not in data:
        raise ValueError("Refusing unmarked demo artifact")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.api_route("/", methods=["GET", "HEAD"])
    @app.api_route("/index.html", methods=["GET", "HEAD"])
    def static_page() -> HTMLResponse:
        return HTMLResponse(data, headers={"X-Content-Type-Options": "nosniff"})

    return app
