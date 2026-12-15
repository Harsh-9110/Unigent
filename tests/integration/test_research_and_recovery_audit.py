from dataclasses import replace
from datetime import timedelta
from decimal import localcontext
from pathlib import Path

import pytest

from src.api.lab import Lab
from src.api.paper import Desk
from src.backtest.engine import run
from src.backtest.metrics import measure
from src.backtest.report import DEFAULT_CONFIG, settings, simulate
from src.backtest.study import study
from src.data.bundle import ingest, verify
from src.data.market import load
from src.data.synthetic import generate
from src.execution.charges import Schedule
from src.execution.exchange import Config
from src.execution.orders import Order
from src.paper.broker import PaperBroker
from src.paper.feed import ReplayFeed
from src.strategy.interface import BuyAndHold, MovingAverage


def equivalent_bundles(tmp_path: Path) -> tuple[Path, Path]:
    original = ingest(tmp_path, seed=42)
    source = tmp_path / "resaved"
    source.mkdir()
    for path in (original / "raw").iterdir():
        raw = path.read_bytes()
        if path.name == "bars.csv":
            raw = raw.replace(b"\n", b"\r\n")
        (source / path.name).write_bytes(raw)
    rebundled = ingest(tmp_path, source=source)
    assert verify(original)["output_sha256"] == verify(rebundled)["output_sha256"]
    return original, rebundled


def test_same_store_holdout_after_resaving_csv(tmp_path: Path) -> None:
    first, other = equivalent_bundles(tmp_path)
    study(first, tmp_path)
    with pytest.raises(ValueError, match="locked"):
        simulate(first, tmp_path, "ma", DEFAULT_CONFIG)
    with pytest.raises(ValueError, match="locked"):
        simulate(other, tmp_path, "ma", DEFAULT_CONFIG)


def test_consumed_holdout_cannot_be_retested_after_resaving_csv(tmp_path: Path) -> None:
    first, other = equivalent_bundles(tmp_path)
    study(first, tmp_path)
    study(first, tmp_path, final=True)
    with pytest.raises(ValueError, match="consumed"):
        study(first, tmp_path)
    with pytest.raises(ValueError, match="consumed"):
        study(other, tmp_path)
    with pytest.raises(ValueError, match="consumed"):
        study(other, tmp_path, final=True)


def test_no_false_fresh_after_last_frame(tmp_path: Path) -> None:
    feed = ReplayFeed(load(generate(42)))
    with PaperBroker(tmp_path / "paper.db", "run", feed, BuyAndHold(), Config()) as p:
        p.replay()
        assert p.cursor == len(feed)
        p.control("kill", "k")
        late = feed[-1].at + timedelta(days=90)
        p.control("tick", "t", late)
        accepted = p.control("reset", "r", late)
        assert not (accepted and p.fresh and not p.halt), (accepted, p.fresh, p.halt)


def test_step_retry_recovers_after_lost_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab = Lab(tmp_path, None, 42)
    desk = Desk(lab)
    seq = desk.state["seq"]

    def fail(*args: object) -> None:
        raise OSError("fault after broker commit, before receipt")

    with monkeypatch.context() as patch:
        patch.setattr("src.api.paper.remember", fail)
        with pytest.raises(OSError):
            desk.apply("same", "step", seq)
    reopened = Desk(lab)
    assert reopened.state["cursor"] == 1
    reply = reopened.apply("same", "step", seq)
    assert reply["cursor"] == reopened.state["cursor"] == 1


def test_report_replay_with_decimal_context() -> None:
    m = load(generate(42))

    from src.backtest.result import Result

    def result(precision: int) -> Result:
        with localcontext() as c:
            c.prec = precision
            r = run(m, MovingAverage(), settings(DEFAULT_CONFIG), charges=Schedule.read())
            return replace(r, metrics=measure([r]))

    a, b = result(28), result(6)
    assert a.fills == b.fills and a.curve == b.curve
    assert a.digest == b.digest, (a.metrics["turnover_pct"], b.metrics["turnover_pct"])


def test_unknown_order_state_rejected() -> None:
    with pytest.raises(ValueError):
        Order("order", "LAB1", "BUY", 2, 100, 0, 1, state="BOGUS")  # type: ignore[arg-type]


def test_no_silent_selection_on_all_stale_data(tmp_path: Path) -> None:
    src = tmp_path / "late"
    src.mkdir()
    for name, raw in generate(42).items():
        if name == "calendar.csv":
            raw = raw.replace(b"T11:00:00Z", b"T13:00:00Z")
        (src / name).write_bytes(raw)
    folder = ingest(tmp_path, source=src)
    with pytest.raises(ValueError, match="stale|halt"):
        study(folder, tmp_path)


def test_late_action_does_not_change_earlier_signal() -> None:
    from src.data.bundle import read_inputs
    from src.data.records import instant

    files = read_inputs(Path("examples/valid"))
    files["actions.csv"] = files["actions.csv"].replace(
        b"2025-01-03T09:00:00Z", b"2025-01-06T11:00:00.0000009Z"
    )
    with pytest.raises(ValueError, match="precision"):
        load(files)
    assert instant("2025-01-02T11:00:00.0000000Z") == instant("2025-01-02T11:00:00Z")


def test_kill_switch_survives_newlines(tmp_path: Path) -> None:
    from src.paper.store import IntegrityError

    src = tmp_path / "same_source"
    src.mkdir()
    for name, raw in generate(42).items():
        (src / name).write_bytes(raw)
    store = tmp_path / "store"
    old = Desk(Lab(store, src, 42))
    old.apply("step-one", "step", 0)
    killed = old.apply("stop", "kill", old.state["seq"])
    assert killed["cursor"] == 1 and killed["halt"] == "KILL"
    price_file = src / "bars.csv"
    price_file.write_bytes(price_file.read_bytes().replace(b"\n", b"\r\n"))
    try:
        new = Desk(Lab(store, src, 42))
    except IntegrityError:
        return
    assert old.feed == new.feed
    with old.open() as p:
        assert p.halt == "KILL"
    assert (new.state["cursor"], new.state["halt"]) == (1, "KILL")


def test_demo_wealth_independent_reconstruction() -> None:
    """Track account wealth independently of the ledger from raw marks and fills."""
    import json

    from src.api.demo import fixtures

    market = load(generate(42))
    reports = json.loads(fixtures())["runs"]
    assert len(reports) == 2
    for report in reports:
        cash = int(report["initial"])
        owned: dict[str, int] = {}
        fees = 0
        assert len(report["curve"]) == 71
        for point in report["curve"]:
            day = point["day"]
            for act in market.actions:
                if act.ex_date.isoformat() == day:
                    qty = owned.get(act.instrument_id, 0)
                    if act.kind == "DIVIDEND":
                        cash += act.cash_paise * qty
                    else:
                        assert act.denominator == 1
                        owned[act.instrument_id] = qty * (act.numerator + int(act.kind == "BONUS"))
            for fill in report["fills"]:
                if fill["day"] == day:
                    q = fill["qty"] * (1 if fill["side"] == "BUY" else -1)
                    i = fill["instrument_id"]
                    owned[i] = owned.get(i, 0) + q
                    assert owned[i] >= 0
                    fees += int(fill["fee"])
                    cash -= q * int(fill["price"]) + int(fill["fee"])
            marks = {b.instrument_id: b.close for b in market.bars if b.session.isoformat() == day}
            wealth = cash + sum(q * marks[i] for i, q in owned.items())
            assert type(wealth) is int and wealth == int(point["equity"])
        assert fees == int(report["metrics"]["fees_paise"])
        assert wealth - int(report["initial"]) == int(report["metrics"]["net_paise"])


def test_receipt_failure_rolls_back_step(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lab = Lab(tmp_path, None, 42)
    desk = Desk(lab)

    def fail(*args: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr("src.api.paper.store_receipt", fail)
        with pytest.raises(OSError, match="disk full"):
            desk.apply("first", "step", 0)
    assert desk.state["cursor"] == Desk(lab).state["cursor"] == 0
    assert desk.apply("first", "step", 0)["cursor"] == 1


def test_legacy_lock_survives_normalization(tmp_path: Path) -> None:
    import sqlite3
    from contextlib import closing
    from hashlib import sha256

    from src.backtest.result import encode

    first, other = equivalent_bundles(tmp_path)
    raw_key = sha256(encode(verify(first)["raw_sha256"])).hexdigest()
    with closing(sqlite3.connect(tmp_path / "experiments.sqlite3")) as db, db:
        db.execute(
            "CREATE TABLE events(id INTEGER PRIMARY KEY,vintage TEXT,kind TEXT,payload TEXT)"
        )
        db.execute(
            "INSERT INTO events VALUES(1,?,'locked',?)",
            (raw_key, encode({"dataset": first.name}).decode()),
        )
    with pytest.raises(ValueError, match="locked"):
        simulate(other, tmp_path, "hold", DEFAULT_CONFIG)


def test_legacy_account_never_silently_replaced(tmp_path: Path) -> None:
    from src.paper.store import IntegrityError

    lab = Lab(tmp_path, None, 42)
    legacy = tmp_path / f"dashboard-{lab.folder.name}.paper.sqlite3"
    legacy.touch()
    with pytest.raises(IntegrityError, match="legacy"):
        Desk(lab)
