"""Private loopback server. Serve the static demo separately, without this API."""

import asyncio
import os
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .public import PUBLIC, demo_mode, read_only

DIST = Path(__file__).resolve().parents[2] / "web/dist"


class Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    seq: int = Field(ge=0)


def create_app(
    store: Path = Path("artifacts/datasets"), source: Path | None = None, seed: int = 42
) -> FastAPI:
    if demo_mode():
        raise RuntimeError("DEMO_MODE forbids private API initialization")
    from .lab import Lab, Trial
    from .paper import Action, Desk
    from .view import MODE, Data

    token = secrets.token_urlsafe(32)
    lab: Lab
    desk: Desk

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        nonlocal lab, desk
        lab = Lab(store, source, seed)
        desk = Desk(lab)
        yield

    app = FastAPI(title="Unigent · SIMULATED", lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def guard(req: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if req.method != "GET" and req.method != "HEAD":
            key = req.headers.get("idempotency-key", "")
            if (
                req.headers.get("origin") != "http://" + req.headers["host"]
                or not secrets.compare_digest(
                    req.headers.get("x-session", "").encode(), token.encode()
                )
                or not 1 <= len(key.strip()) <= 128
            ):
                return JSONResponse(
                    {"mode": MODE, "detail": "Refresh this local session and retry."},
                    status_code=403,
                )
        response = await call_next(req)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.get("/api/session")
    def session() -> Data:
        return {"mode": MODE, "token": token}

    @app.get("/api/runs")
    def runs() -> Data:
        return {"mode": MODE, "runs": lab.runs()}

    @app.post("/api/runs")
    def backtest(spec: Trial, request: Request) -> Data:
        return lab.backtest("user-" + request.headers["idempotency-key"], spec)

    @app.get("/api/runs/{run_id}")
    def report(run_id: str) -> Data:
        return lab.get(run_id)

    @app.get("/api/paper")
    def paper() -> Data:
        return desk.state

    @app.post("/api/paper/{action}")
    def control(action: Action, command: Command, request: Request) -> Data:
        return desk.apply(request.headers["idempotency-key"], action, command.seq)

    @app.websocket("/api/stream")
    async def stream(ws: WebSocket) -> None:
        if ws.headers.get("origin") != "http://" + ws.headers["host"]:
            await ws.close(code=1008)
            return
        await ws.accept()
        previous = -1
        try:
            while True:
                snapshot = desk.state
                if snapshot["seq"] != previous:
                    await ws.send_json(dict(mode=MODE, paper=snapshot))
                    previous = snapshot["seq"]
                try:
                    if (await asyncio.wait_for(ws.receive(), timeout=0.25))[
                        "type"
                    ] == "websocket.disconnect":
                        break
                except TimeoutError:
                    pass
        except WebSocketDisconnect:
            pass

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True))
    return app


def local() -> FastAPI:
    if demo_mode():
        return read_only(PUBLIC)
    directory = os.getenv("INPUT")
    return create_app(
        Path(os.getenv("STORE", "artifacts/datasets")),
        Path(directory) if directory else None,
        int(os.getenv("SEED", "42")),
    )
