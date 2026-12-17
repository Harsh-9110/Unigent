import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from src.data.records import HEADERS, IST, DataError
from src.paper import forward as fw

FIRST = datetime(2026, 12, 17, 16, 0, tzinfo=IST)
NAMES = {f"INE{i:09}": f"TEST{i}" for i in range(5)}
PRICES = {i: ("100", "101", "99", "100", "90000") for i in NAMES}
ACTIONS = (HEADERS["actions.csv"] + "\n").encode()


def test_restart_duplicate_gap_rewrite_and_kill(tmp_path: Path) -> None:
    path = tmp_path / "journal.sqlite"
    first = fw.advance(path, FIRST, "15:30", NAMES, PRICES, ACTIONS, [])
    assert first.accounts["hold"]["pending_orders"] == 5
    assert fw.status(path) == first
    assert fw.advance(path, FIRST, "15:30", NAMES, PRICES, ACTIONS, []) == first
    with pytest.raises(DataError, match="duplicate"):
        fw.advance(
            path,
            FIRST,
            "15:30",
            NAMES,
            dict.fromkeys(NAMES, ("101", "101", "101", "101", "10")),
            ACTIONS,
            [],
        )
    with pytest.raises(DataError, match="gap"):
        fw.advance(path, FIRST + timedelta(days=2), "15:30", NAMES, PRICES, ACTIONS, [])
    with pytest.raises(DataError, match="stale"):
        fw.advance(path, FIRST + timedelta(days=1, hours=3), "15:30", NAMES, PRICES, ACTIONS, [])
    assert fw.status(path) == first
    killed = fw.status(path, kill=True)
    assert killed.accounts["hold"]["pending_orders"] == 0
    assert killed.killed and fw.status(path) == killed
    with pytest.raises(DataError, match="killed"):
        fw.advance(path, FIRST + timedelta(days=1), "15:30", NAMES, PRICES, ACTIONS, [])


def test_atomic_fill_and_integrity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "journal.sqlite"
    first = fw.advance(path, FIRST, "15:30", NAMES, PRICES, ACTIONS, [])
    then = FIRST + timedelta(days=1)
    with monkeypatch.context() as patch:

        def crash(*args: object) -> None:
            raise RuntimeError("power loss")

        patch.setattr(fw, "save", crash)
        with pytest.raises(RuntimeError):
            fw.advance(path, then, "15:30", NAMES, PRICES, ACTIONS, [])
    assert fw.status(path) == first
    second = fw.advance(path, then, "15:30", NAMES, PRICES, ACTIONS, [])
    assert second.accounts["hold"]["fills"] == 5 and second.accounts["hold"]["fees_paise"] > 0
    assert fw.status(path) == second
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE state SET trace=x'00'")
    with pytest.raises(DataError, match="integrity"):
        fw.status(path)


def test_action_history_cannot_be_revised(tmp_path: Path) -> None:
    path = tmp_path / "journal.sqlite"
    fw.advance(path, FIRST, "15:30", NAMES, PRICES, ACTIONS, [])
    extra = ACTIONS + b"div,INE000000000,DIVIDEND,2026-12-18,2026-12-16T10:00:00Z,,,1.00\n"
    last = fw.advance(path, FIRST + timedelta(days=1), "15:30", NAMES, PRICES, extra, [])
    with pytest.raises(DataError, match="historical actions"):
        fw.advance(
            path,
            FIRST + timedelta(days=4),
            "15:30",
            NAMES,
            PRICES,
            ACTIONS,
            [date(2026, 12, 19), date(2026, 12, 20)],
        )
    assert fw.latest(path) == last
