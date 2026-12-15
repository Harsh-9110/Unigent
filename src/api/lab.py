"""Local, single-user experiment catalog. No client-selected filesystem paths."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Literal, Self

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.backtest.experiments import Registry
from src.backtest.report import DEFAULT_CONFIG, execute, inputs, settings
from src.backtest.result import encode
from src.data.bundle import ingest, verify
from src.execution.charges import Schedule
from src.strategy.interface import BuyAndHold, MovingAverage

from .view import Data, project, summary


class Trial(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    strategy: Literal["ma", "hold"] = "ma"
    shares: int = Field(default=10, ge=1, le=100000)
    fast: int = Field(default=3, ge=1, le=249)
    slow: int = Field(default=10, ge=2, le=250)
    cost: int = Field(default=1, ge=0, le=2)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.fast >= self.slow:
            raise ValueError("fast window must be shorter than slow")
        return self


class Lab:
    def __init__(self, store: Path, source: Path | None, seed: int) -> None:
        self.store = store
        self.folder = ingest(store, source=source, seed=seed)
        self.manifest = verify(self.folder)
        with closing(Registry(store, self.folder, self.manifest)) as log:
            log.expose()
            self.market_id = log.vintage
            self.code = log.meta["code_sha256"]
        self.market = inputs(self.folder, self.manifest)
        self.config = settings(DEFAULT_CONFIG)
        self.charges = Schedule.read()
        identity = sha256(
            encode([self.folder.name, self.code, self.charges.digest, asdict(self.config)])
        ).hexdigest()
        self.db = store / f"dashboard-{identity}.sqlite3"
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS commands(key TEXT PRIMARY KEY, request TEXT NOT NULL, response TEXT NOT NULL);
            """)
        self.backtest("default-hold", Trial(strategy="hold"))
        self.backtest("default-ma", Trial())

    def runs(self) -> list[Data]:
        with closing(sqlite3.connect(self.db)) as db:
            return [
                summary(json.loads(row[0]))
                for row in db.execute("SELECT payload FROM reports ORDER BY rowid DESC")
            ]

    def get(self, run_id: str) -> Data:
        with closing(sqlite3.connect(self.db)) as db:
            row = db.execute("SELECT payload FROM reports WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "Unknown run")
            return dict(json.loads(row[0]))

    def backtest(self, key: str, spec: Trial) -> Data:
        req = spec.model_dump_json()
        with closing(sqlite3.connect(self.db, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            cached = retry(db, key, req)
            if cached:
                return self.get(cached["id"])
            strategy = (
                BuyAndHold(spec.shares)
                if spec.strategy == "hold"
                else MovingAverage(spec.fast, spec.slow, spec.shares)
            )
            with closing(Registry(self.store, self.folder, self.manifest)) as log:
                log.expose()
                with log.attempt({"study": "dashboard", **spec.model_dump()}) as entry:
                    run = execute(
                        log,
                        entry["attempt"],
                        self.store,
                        self.market,
                        strategy,
                        self.config,
                        self.charges,
                        spec.cost,
                        "full",
                    )
                    report = project(run)
                    entry["digest"] = report["id"]
            db.execute(
                "INSERT OR IGNORE INTO reports VALUES (?,?)",
                (report["id"], encode(report).decode()),
            )
            remember(db, key, req, {"id": report["id"]})
            return report


def retry(db: sqlite3.Connection, key: str, req: str) -> Data | None:
    row = db.execute("SELECT request,response FROM commands WHERE key=?", (key,)).fetchone()
    if row is None:
        return None
    if req != row[0]:
        raise HTTPException(409, "Idempotency key already used for another request")
    return dict(json.loads(row[1]))


def remember(db: sqlite3.Connection, key: str, req: str, response: Data) -> None:
    db.execute("INSERT INTO commands VALUES(?,?,?)", (key, req, encode(response).decode()))
