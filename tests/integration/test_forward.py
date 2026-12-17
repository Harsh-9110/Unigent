import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from src.data.records import HEADERS, IST, DataError
from src.paper import forward as fw

FIRST = datetime(2026, 12, 17, 16, 0, tzinfo=IST)
NAMES = {f"INE{i:09}": f"TEST{i}" for i in range(5)}
PRICES: dict[str, tuple[str, ...]] = {i: ("100", "101", "99", "100", "90000") for i in NAMES}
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


def test_terminal_forward_from_master_to_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import json

    from src.online import daily, indstocks

    master = "EXCH,SECURITY_ID,TRADING_SYMBOL,SERIES,ISIN\n" + "".join(
        f"NSE,{100 + i},{symbol},EQ,{isin}\n" for i, (isin, symbol) in enumerate(NAMES.items())
    )
    paths = []

    def fetch(path: str, token: str) -> bytes:
        paths.append(path)
        assert token == "placeholder-credential"
        if path == indstocks.MASTER:
            return master.encode()
        assert path == indstocks.daily_path(
            [f"NSE_{i}" for i in range(100, 105)], FIRST.date(), FIRST.date()
        )
        row = dict(ts=indstocks.midnight(FIRST.date()) // 1000, o=100, h=101, l=99, c=100, v=90000)
        return json.dumps(
            dict(success=True, data={f"NSE_{i}": {"candles": [row]} for i in range(100, 105)})
        ).encode()

    monkeypatch.setattr(indstocks, "fetch", fetch)
    answers = iter(["15:30", " ".join(NAMES.values()), "YES"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    daily.collect(tmp_path, lambda: "placeholder-credential", lambda: FIRST)
    daily.collect(tmp_path, lambda: "placeholder-credential", lambda: FIRST)
    assert len(paths) == 2
    output = capsys.readouterr().out
    assert "hold" in output and "optimized" in output and "placeholder-credential" not in output
    assert all(b"placeholder-credential" not in p.read_bytes() for p in tmp_path.iterdir())
