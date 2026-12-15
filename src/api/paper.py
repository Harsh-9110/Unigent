"""One dedicated simulated paper account. Commands target its committed sequence."""

import sqlite3
from dataclasses import replace
from threading import Lock
from typing import Literal

from fastapi import HTTPException

from src.backtest.experiments import market_key
from src.data.bundle import inputs, verify
from src.paper.broker import PaperBroker
from src.paper.feed import ReplayFeed
from src.paper.store import IntegrityError
from src.strategy.interface import MovingAverage

from .lab import Lab, retry
from .lab import remember as store_receipt
from .view import MODE, Data, project

type Action = Literal["step", "kill", "reset", "disconnect", "reconnect"]


def remember(desk: "Desk", state: Data) -> None:
    """Publish a snapshot only after the transaction has committed."""
    desk.state = state


class Desk:
    def __init__(self, lab: Lab) -> None:
        self.lab = lab
        self.feed = ReplayFeed(lab.market)
        self.lock = Lock()
        # A code change must not silently replace a halted account.
        for legacy in lab.store.glob("dashboard-*.paper.sqlite3"):
            folder = lab.store / legacy.name.removeprefix("dashboard-").removesuffix(
                ".paper.sqlite3"
            )
            if market_key(inputs(folder, verify(folder))) == lab.market_id:
                raise IntegrityError(
                    "reconcile legacy dashboard account using its original checkout"
                )
        self.path = lab.store / f"paper-dashboard-{lab.market_id}.sqlite3"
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
            dataset=self.lab.market_id,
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
        with self.lock, self.open() as p:
            with p.store.exclusive() as tx:
                # Reuse the SQLite transaction that commits the broker batch.
                db = tx.connection.driver_connection
                if not isinstance(db, sqlite3.Connection):
                    raise IntegrityError("dashboard requires local SQLite")
                db.execute(
                    "CREATE TABLE IF NOT EXISTS commands(key TEXT PRIMARY KEY, request TEXT, response TEXT)"
                )
                cached = retry(db, key, req)
                if cached is not None:
                    self.state = self.snapshot(p)
                    return cached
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
                store_receipt(db, key, req, state)
            remember(self, state)
            return state
