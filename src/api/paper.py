"""One dedicated simulated paper account. Commands target its committed sequence."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from threading import Lock
from typing import Literal

from fastapi import HTTPException

from src.paper.broker import PaperBroker
from src.paper.feed import ReplayFeed
from src.strategy.interface import MovingAverage

from .lab import Lab, remember, retry
from .view import MODE, Data, project

type Action = Literal["step", "kill", "reset", "disconnect", "reconnect"]


class Desk:
    def __init__(self, lab: Lab) -> None:
        self.lab = lab
        self.feed = ReplayFeed(lab.market)
        self.lock = Lock()
        # A code change must not silently replace a halted account.
        self.path = lab.store / f"dashboard-{lab.folder.name}.paper.sqlite3"
        with self.open(True) as broker:
            self.state = self.snapshot(broker)

    def open(self, create: bool = False) -> PaperBroker:
        return PaperBroker(
            self.path,
            "dashboard",
            self.feed,
            MovingAverage(),
            self.lab.config,
            charges=self.lab.charges,
            dataset=self.lab.folder.name,
            code_digest=self.lab.code,
            create=create,
        )

    def snapshot(self, p: PaperBroker) -> Data:
        result = replace(
            p.result(), source=self.lab.manifest["source"], seed=self.lab.manifest["seed"]
        )
        return dict(
            mode=MODE,
            seq=len(result.events),
            cursor=p.cursor,
            sessions=len(self.feed),
            halt=p.halt,
            connected=p.connected,
            fresh=p.fresh,
            available=str(p.balance.available),
            equity=str(p.balance.equity),
            open_orders=len(p.open_orders),
            report=project(result),
        )

    def apply(self, key: str, action: Action, seq: int) -> Data:
        req = f"{action}/{seq}"
        with self.lock, closing(sqlite3.connect(self.path.with_suffix(".requests"))) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS commands(key TEXT PRIMARY KEY, request TEXT, response TEXT)"
            )
            db.execute("BEGIN IMMEDIATE")
            cached = retry(db, key, req)
            if cached:
                return cached
            with self.open() as p:
                if action != "kill" and seq != len(p.result().events):
                    raise HTTPException(409, "Account changed. Refresh before retrying.")
                if action == "step":
                    if p.cursor == len(self.feed) or not p.send(self.feed[p.cursor]):
                        raise HTTPException(
                            409, "No session available. Check connectivity and cursor."
                        )
                else:
                    p.control(action, key)
                state = self.snapshot(p)
                self.state = state
                remember(db, key, req, state)
                return state
