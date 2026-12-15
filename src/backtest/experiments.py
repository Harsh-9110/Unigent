"""Append-only audit trail and local access policy for a sealed market vintage."""

import json
import sqlite3
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Any

from src.backtest.result import encode
from src.data.bundle import inputs, verify
from src.data.records import DataError, Market

ROOT = Path(__file__).resolve().parents[2]


def provenance() -> dict[str, str]:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL, text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "unversioned"
    paths = [*sorted((ROOT / "src").rglob("*.py")), ROOT / "uv.lock"]
    code = {p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in paths}
    return {"commit": commit, "code_sha256": sha256(encode(code)).hexdigest()}


def market_key(market: Market) -> str:
    """Hash ordered, validated observations independently of file encoding."""
    h = sha256(b"unigent-market-v1")
    for group in (market.bars, market.actions):
        for row in group:
            h.update(encode(asdict(row)))
    return h.hexdigest()


class Registry:
    def __init__(self, store: Path, folder: Path, manifest: dict[str, Any]) -> None:
        store.mkdir(parents=True, exist_ok=True)
        self.vintage = market_key(inputs(folder, manifest))
        self.db = sqlite3.connect(store / "experiments.sqlite3", timeout=30)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS events(
            id INTEGER PRIMARY KEY, vintage TEXT NOT NULL,
            kind TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS identities(vintage TEXT PRIMARY KEY,market TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS by_market ON events(vintage,kind,id);
        CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events
          BEGIN SELECT RAISE(ABORT,'append only'); END;
        CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events
          BEGIN SELECT RAISE(ABORT,'append only'); END;
        """)
        try:
            self._index_history(store)
        except BaseException:
            self.db.close()
            raise
        self.meta = {
            **provenance(),
            "dataset": folder.name,
            "seed": manifest["seed"],
            "source": manifest["source"],
        }

    def _index_history(self, store: Path) -> None:
        # Preserve append-only history. Older keys referred to exact CSV bytes.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            legacy = self.db.execute("""
                SELECT e.vintage, e.payload FROM events e
                LEFT JOIN identities i ON e.vintage=i.vintage
                WHERE i.vintage IS NULL AND e.kind IN ('exposed','locked')
            """).fetchall()
            for key, payload in legacy:
                name = json.loads(payload)["dataset"]
                if (
                    not isinstance(name, str)
                    or len(name) != 64
                    or any(c not in "0123456789abcdef" for c in name)
                ):
                    raise DataError("invalid legacy dataset reference")
                folder = store / name
                manifest = verify(folder)
                if key != sha256(encode(manifest["raw_sha256"])).hexdigest():
                    raise DataError("legacy dataset identity mismatch")
                identity = market_key(inputs(folder, manifest))
                self.db.execute("INSERT OR IGNORE INTO identities VALUES(?,?)", (key, identity))
            self.db.execute(
                "INSERT OR IGNORE INTO identities VALUES(?,?)", (self.vintage, self.vintage)
            )

    def close(self) -> None:
        self.db.close()

    def last(self, kind: str) -> dict[str, Any] | None:
        row = self.db.execute(
            "SELECT payload FROM events WHERE vintage IN "
            "(SELECT vintage FROM identities WHERE market=?) AND kind=? ORDER BY id DESC LIMIT 1",
            (self.vintage, kind),
        ).fetchone()
        return None if row is None else dict(json.loads(row[0]))

    def _add(self, kind: str, payload: dict[str, Any]) -> int:
        n = self.db.execute(
            "INSERT INTO events(vintage,kind,payload) VALUES(?,?,?)",
            (self.vintage, kind, encode(payload).decode()),
        ).lastrowid
        if n is None:
            raise RuntimeError("missing experiment ID")
        return n

    @contextmanager
    def attempt(
        self, parameters: dict[str, Any], parent: int | None = None
    ) -> Iterator[dict[str, Any]]:
        with self.db:
            n = self._add("started", {**self.meta, "parameters": parameters, "parent": parent})
        outcome: dict[str, Any] = {"attempt": n}
        try:
            yield outcome
        except BaseException as exc:
            with self.db:
                self._add("failed", {"attempt": n, "error": type(exc).__name__, "reason": str(exc)})
            raise
        else:
            with self.db:
                self._add("finished", outcome)

    def expose(self) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.last("locked"):
                raise ValueError(
                    "locked dataset: full backtest or inspection forbidden in this store"
                )
            if not self.last("exposed"):
                self._add("exposed", self.meta)

    def claim(self, plan: dict[str, Any], final: bool) -> str | None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.last("exposed"):
                raise ValueError("previously exposed dataset requires a fresh holdout")
            if self.last("consumed"):
                raise ValueError("test set consumed: use a fresh dataset")
            lock = self.last("locked")
            if lock and encode(lock) != encode(plan):
                raise ValueError("locked plan or implementation changed")
            if final:
                frozen = self.last("frozen")
                if not lock or not frozen:
                    raise ValueError("validation must produce a frozen selection first")
                self._add("consumed", frozen)
                return str(frozen["choice"])
            if not lock:
                self._add("locked", plan)
            return None

    def freeze(self, choice: str, report_hash: str) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            frozen = self.last("frozen")
            if self.last("consumed"):
                raise ValueError("holdout already consumed")
            record = {"choice": choice, "validation_digest": report_hash}
            if frozen is not None and frozen != record:
                raise ValueError("validation replay changed the frozen selection")
            if not frozen:
                self._add("frozen", record)
