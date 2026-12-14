import os
import sqlite3
import subprocess
import sys
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from src.backtest.engine import run
from src.data.market import load
from src.data.records import Market
from src.data.synthetic import generate
from src.execution.charges import Schedule
from src.execution.exchange import Config
from src.execution.orders import State
from src.paper.broker import PaperBroker
from src.paper.feed import ReplayFeed
from src.paper.store import IntegrityError, StaleWriter
from src.risk.gateway import Limits
from src.strategy.interface import BuyAndHold, MovingAverage

CFG = Config(participation_bps=10, buy_fee=1)
MARKET = load(generate(42))
FEED = ReplayFeed(MARKET)


def broker(path: Path) -> PaperBroker:
    return PaperBroker(path, "test", FEED, BuyAndHold(), CFG)


def test_stale_clock_cancels_before_fill_and_persists(tmp_path: Path) -> None:
    db = tmp_path / "paper.db"
    with broker(db) as p:
        p.send(FEED[0])
        assert p.balance.available < CFG.cash
        late = FEED[1].at + timedelta(seconds=301)
        p.control("tick", "deadline", late)
        assert p.halt == "STALE" and not p.fresh
        assert p.balance.available == CFG.cash and not p.open_orders
    with broker(db) as p:
        assert p.halt == "STALE"
        assert not p.control("reset", "too-early")
        p.send(FEED[1], received=late)
        assert not p.result().fills and not p.fresh
        p.send(FEED[2])
        assert p.fresh and p.halt == "STALE"
        assert p.control("reset", "reviewed")
        assert not p.halt


def test_duplicate_frames_survive_restart_and_conflicts_latch(tmp_path: Path) -> None:
    db = tmp_path / "db"
    with broker(db) as p:
        for frame in FEED[:3]:
            assert p.send(frame)
        digest = p.result().digest
        assert not p.send(FEED[1])
        assert p.result().digest == digest
    with broker(db) as p:
        assert not p.send(FEED[1])
        assert p.result().digest == digest
        assert not p.send(replace(FEED[1], bars=FEED[1].bars[:1]))
        assert p.halt == "CONFLICT"
        assert not p.control("reset", "unsafe")
    with broker(db) as p:
        assert p.halt == "CONFLICT"


def test_disconnect_requires_reconnect_fresh_data_and_manual_reset(tmp_path: Path) -> None:
    db = tmp_path / "db"
    with broker(db) as p:
        p.send(FEED[0])
        assert p.control("disconnect", "lost")
        assert not p.connected and not p.open_orders
        assert not p.send(FEED[1])
        assert p.cursor == 1
    with broker(db) as p:
        assert not p.connected and p.halt == "DISCONNECTED"
        p.control("reconnect", "online")
        assert not p.control("reset", "early")
        p.send(FEED[1])
        assert p.halt and p.control("reset", "manual")
        assert not p.result().fills


def test_kill_wins_at_boundary_does_not_unwind_prior_fills(tmp_path: Path) -> None:
    path = tmp_path / "db"
    with broker(path) as p:
        p.send(FEED[0])
        p.control("kill", "panic", FEED[1].at)
        assert not p.control("kill", "panic", FEED[1].at)
        p.send(FEED[1])
        assert p.halt == "KILL" and not p.result().fills
        assert all(o.state == State.CANCELLED for o in p.result().orders)
    with broker(path) as p:
        assert p.halt == "KILL" and not p.open_orders
    with broker(tmp_path / "post") as p:
        p.replay(2)
        positions = p.balance.positions
        p.control("kill", "panic")
        assert positions and positions == p.balance.positions


def test_restart_reduces_facts_without_rematching(tmp_path: Path) -> None:
    db = tmp_path / "db"
    expected = run(MARKET, MovingAverage(), Config(), charges=Schedule.read())

    def open_paper() -> PaperBroker:
        return PaperBroker(db, "ma", FEED, MovingAverage(), Config(), charges=Schedule.read())

    with open_paper() as p:
        p.replay(42)
    with (
        patch.object(MovingAverage, "on_close", side_effect=AssertionError("strategy replayed")),
        patch("src.backtest.engine.match", side_effect=AssertionError("rematched")),
    ):
        with open_paper() as p:
            p.reconcile()
            assert p.cursor == 42
    with open_paper() as p:
        p.replay()
        assert p.result().encode() == expected.encode()
        p.reconcile()


def test_hard_process_exit_between_fill_insert_and_postings(tmp_path: Path) -> None:
    db = tmp_path / "crash.db"
    with broker(db) as p:
        p.send(FEED[0])
        before = p.result().digest
    script = """
import os
import sys
from pathlib import Path
from sqlalchemy import event
from src.data.market import load
from src.data.synthetic import generate
from src.execution.exchange import Config
from src.strategy.interface import BuyAndHold
from src.paper.broker import PaperBroker
from src.paper.feed import ReplayFeed
feed=ReplayFeed(load(generate(42)))
p=PaperBroker(Path(sys.argv[1]),"test",feed,BuyAndHold(),Config(participation_bps=10,buy_fee=1))
@event.listens_for(p.store.engine,"after_cursor_execute")
def crash(conn,cursor,statement,params,ctx,many):
    if "INSERT INTO paper_fills" in statement:
        os._exit(76)
p.send(feed[1])
"""
    proc = subprocess.run([sys.executable, "-c", script, str(db)], timeout=30, check=False)
    assert proc.returncode == 76
    with broker(db) as p:
        assert p.cursor == 1 and p.result().digest == before
        p.send(FEED[1])
        assert p.result().fills
    with broker(db) as p:
        assert not p.send(FEED[1])
        p.replay()
        assert p.result().digest == run(MARKET, BuyAndHold(), CFG).digest


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM paper_batches WHERE revision=2",
        "UPDATE paper_fills SET payload='{}'",
        "DELETE FROM paper_postings",
        "UPDATE paper_runs SET projection='{}'",
    ],
)
def test_corruption_refuses_restart(tmp_path: Path, sql: str) -> None:
    db = tmp_path / "db"
    with broker(db) as p:
        p.replay(3)
    with sqlite3.connect(db) as conn:
        assert conn.execute(sql).rowcount > 0
    with pytest.raises(IntegrityError):
        broker(db)


def test_stale_writer_and_changed_config_cannot_overwrite_kill(tmp_path: Path) -> None:
    path = tmp_path / "db"
    with broker(path) as a, broker(path) as b:
        a.control("kill", "stop")
        with pytest.raises(StaleWriter):
            b.send(FEED[0])
    with pytest.raises(IntegrityError):
        PaperBroker(path, "test", FEED, BuyAndHold(), Config())
    with broker(path) as p:
        assert p.halt == "KILL" and p.cursor == 0


def test_late_packets_and_missing_sessions_fail_closed(tmp_path: Path) -> None:
    with broker(tmp_path / "db") as p:
        p.send(FEED[0])
        p.send(FEED[1], received=FEED[1].at + timedelta(hours=1))
        assert p.halt == "STALE" and not p.result().fills
    with broker(tmp_path / "gap") as p:
        p.send(FEED[0])
        assert not p.send(FEED[2])
        assert p.halt == "GAP" and not p.open_orders


def test_fee_alone_hits_loss_cap_and_blocks_strategy(tmp_path: Path) -> None:
    bars = tuple(
        replace(b, open=1000, close=1000, high=1000, low=1000, volume=100)
        for b in MARKET.bars[:6]
        if b.instrument_id == "LAB1"
    )
    feed = ReplayFeed(Market(bars, ()))
    with PaperBroker(
        tmp_path / "loss",
        "x",
        feed,
        BuyAndHold(),
        Config(buy_fee=1),
        limits=Limits(daily_loss_paise=10),
    ) as p:
        p.replay(2)
        assert p.halt == "DAILY_LOSS"
        assert not p.control("reset", "early")
        p.send(feed[2])
        assert p.halt and p.control("reset", "manual")


def test_configured_database_roundtrip(tmp_path: Path) -> None:
    url = os.environ.get("UNIGENT_TEST_DB")
    target: str | Path = url or tmp_path / "local"
    from uuid import uuid4

    name = uuid4().hex
    with PaperBroker(target, name, FEED, BuyAndHold(), CFG) as p:
        p.replay(3)
        digest = p.result().digest
    with PaperBroker(target, name, FEED, BuyAndHold(), CFG) as p:
        assert p.result().digest == digest
        assert not p.send(FEED[1])
        p.reconcile()


def test_calendar_grace_and_stale_handle_after_rollback(tmp_path: Path) -> None:
    path = tmp_path / "db"
    with broker(path) as p:
        p.replay(3)
        p.control("tick", "sunday", FEED[2].at + timedelta(days=2))
        assert p.fresh and not p.halt
        p.control("tick", "grace", FEED[3].at + timedelta(seconds=300))
        assert p.fresh and not p.halt
        with (
            patch.object(p.store, "append", side_effect=OSError("disk full")),
            pytest.raises(OSError),
        ):
            p.send(FEED[3])
        with pytest.raises(IntegrityError):
            p.result()
    with broker(path) as p:
        assert p.cursor == 3 and p.send(FEED[3]) and not p.halt


def test_reset_cannot_clear_conflicting_command_or_corruption(tmp_path: Path) -> None:
    path = tmp_path / "db"
    with broker(path) as p:
        p.send(FEED[0])
        assert p.control("kill", "id")
        assert not p.control("reset", "id")
        assert p.halt == "CONFLICT"
        assert not p.send(FEED[1])
    with broker(path) as p:
        assert p.halt == "CONFLICT"
    with broker(tmp_path / "post") as p:
        p.replay(3)
        p.control("kill", "stop")
        with sqlite3.connect(tmp_path / "post") as c:
            c.execute("DELETE FROM paper_postings")
        with pytest.raises(IntegrityError):
            p.control("reset", "review")
        with pytest.raises(IntegrityError):
            p.send(FEED[3])


def test_no_implicit_new_run_on_control_or_remote_database(tmp_path: Path) -> None:
    with pytest.raises(IntegrityError, match="unknown"):
        PaperBroker(tmp_path / "db", "typo", FEED, BuyAndHold(), CFG, create=False)
    for url in (
        "postgresql+psycopg://remote.invalid/db",
        "postgresql+psycopg://127.0.0.1/db?host=example.org",
    ):
        with pytest.raises(ValueError, match="local"):
            PaperBroker(url, "test", FEED, BuyAndHold(), CFG)


def test_kill_from_older_console_preserves_newer_committed_fill(tmp_path: Path) -> None:
    db = tmp_path / "db"
    with broker(db) as console, broker(db) as writer:
        writer.replay(2)
        prior = writer.result().fills
        assert prior and console.control("kill", "panic")
        assert console.result().fills == prior and console.halt == "KILL"
        with pytest.raises(StaleWriter):
            writer.send(FEED[2])
    with broker(db) as p:
        assert p.cursor == 2 and p.halt == "KILL" and not p.open_orders


def test_stale_valuation_does_not_reset_loss_baseline(tmp_path: Path) -> None:
    bars = tuple(
        replace(f.bars[0], open=price, close=price, high=price, low=price, volume=100)
        for f, price in zip(FEED[:5], (1000, 1000, 900, 900, 900), strict=True)
    )
    feed = ReplayFeed(Market(bars, ()))

    def opened() -> PaperBroker:
        return PaperBroker(
            tmp_path / "db",
            "loss",
            feed,
            BuyAndHold(),
            Config(),
            limits=Limits(daily_loss_paise=900),
        )

    with opened() as p:
        p.replay(2)
        p.send(feed[2], received=feed[2].at + timedelta(seconds=301))
        assert not p.fresh
    with opened() as p:
        p.send(feed[3])
        assert p.fresh and not p.control("reset", "still-breached")
        p.send(feed[4])
        assert p.control("reset", "next-day")
