"""No network or broker account. Exercise the private browser path with fictional prices."""

import csv
import http.client
import io
import json
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from src.data.records import IST, DataError
from src.data.synthetic import generate
from src.online import cli
from src.online import indstocks as feed

DAY = date(2025, 1, 2)
CODE = "NSE_3045"


def stamp(d: date) -> int:
    return int(datetime.combine(d, time(9, 15), IST).timestamp())


def candle(d: date) -> dict[str, int]:
    return dict(ts=stamp(d), o=100, h=103, l=98, c=101, v=1000)


def body(*items: object) -> bytes:
    return json.dumps({"success": True, "data": {CODE: {"candles": list(items)}}}).encode()


def test_daily_contract() -> None:
    start = DAY - timedelta(days=1)
    path = feed.daily_path([CODE], start, DAY)
    assert (
        path
        == "/market/historical/1day?scrip-codes=NSE_3045&start_time=1735669800000&end_time=1735842600000"
    )
    payload = body(candle(DAY), candle(start)).replace(b'"c": 101', b'"c": 101.05')
    data = feed.decode(payload, [CODE], start, DAY)
    assert data[CODE][DAY] == ("100", "103", "98", "101.05", "1000")
    for bad in ([], [CODE, CODE], ["NFO_123"], ["NSE_123&x=3"], [f"NSE_{i + 1}" for i in range(6)]):
        with pytest.raises(DataError):
            feed.daily_path(bad, start, DAY)
    with pytest.raises(DataError):
        feed.daily_path([CODE], DAY, DAY + timedelta(days=365))


@pytest.mark.parametrize(
    "raw",
    [
        b'{"success":true,"data":{}}',
        b'{"success":false}',
        b'{"success":true,"success":true}',
        b'{"success":true,"data":{"NSE_3045":{"candles":null}}}',
        body(),
        body(candle(DAY), candle(DAY)),
        body(candle(DAY + timedelta(days=1))),
        body(dict(candle(DAY), ts=stamp(DAY) * 1000)),
        body(dict(candle(DAY), v=True)),
        body(dict(candle(DAY), o=104)),
        body(dict(candle(DAY), c=100.001)),
        body(dict(candle(DAY), c=100.001)).replace(b"100.001", b"100.000000000000000001"),
        body(dict(candle(DAY), c="101")),
        body(dict(candle(DAY), v=-1)),
    ],
)
def test_fail_closed_daily(raw: bytes) -> None:
    with pytest.raises(DataError):
        feed.decode(raw, [CODE], DAY, DAY)


def test_one_get_and_sanitized_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    status = 200
    marker = "private-value"

    class Conn:
        def __init__(self, host: str, timeout: int) -> None:
            assert host == "api.indstocks.com" and 0 < timeout <= 30

        def request(self, method: str, path: str, headers: dict[str, str]) -> None:
            assert method == "GET" and headers["Authorization"] == marker and marker not in path
            calls.append(path)

        def getresponse(self) -> "Conn":
            if status < 0:
                raise OSError(marker)
            return self

        @property
        def status(self) -> int:
            return status

        def read(self, n: int) -> bytes:
            return body(candle(DAY))

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Conn)
    path = feed.daily_path([CODE], DAY, DAY)
    assert feed.fetch(path, marker) == body(candle(DAY))
    for response_status in (301, 307, 401, 429, 500, -1):
        status = response_status
        with pytest.raises(DataError) as exc:
            feed.fetch(path, marker)
        assert marker not in str(exc.value)
    for destination in ("/orders", "https://example.invalid/", "/market/historical/1day/../orders"):
        with pytest.raises(DataError):
            feed.fetch(destination, marker)
    assert calls == [path] * 7


def test_demo_or_unattended_never_prompts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "getpass", lambda *a: pytest.fail("secret prompt"))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(DataError, match="terminal"):
        cli.secret()
    monkeypatch.setenv("DEMO_MODE", "1")
    for option in ("check", "lab-data", "forward", "forward-status", "forward-kill"):
        assert cli.main([option]) == 1


def test_probe_never_saves_or_prints_prices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "secret", lambda: "fictional")
    monkeypatch.setattr(feed, "fetch", lambda path, token: body(candle(DAY)))
    cli.probe(DAY + timedelta(days=1))
    assert not list(tmp_path.iterdir())
    result = capsys.readouterr()
    assert "1 daily" in result.out and "fictional" not in str(result) and "101" not in result.out


@pytest.mark.parametrize("advanced", [False, True])
def test_five_from_indstocks_to_locked_research(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, advanced: bool
) -> None:
    meta = tmp_path / "private" / "indstocks"
    meta.mkdir(parents=True)
    source = generate(42, days=185 if advanced else 100)
    (meta / "calendar.csv").write_bytes(source["calendar.csv"])
    (meta / "actions.csv").write_bytes(source["actions.csv"].splitlines()[0] + b"\n")
    ids = [f"INE{i:08d}1" for i in range(5)]
    with (meta / "instruments.csv").open("w") as f:
        f.write("instrument_id,symbol,series,valid_from,valid_to\n")
        for i, isin in enumerate(ids):
            f.write(f"{isin},TEST{i},EQ,2025-01-01,2025-12-31\n")
    master = "EXCH,SECURITY_ID,TRADING_SYMBOL,SERIES,ISIN\n" + "".join(
        f"NSE,{700 + i},TEST{i},EQ,{isin}\n" for i, isin in enumerate(ids)
    )
    days = [
        date.fromisoformat(row["session"])
        for row in csv.DictReader(io.StringIO(source["calendar.csv"].decode()))
        if row["close_ist"] != "CLOSED"
    ]
    data = {f"NSE_{700 + i}": {"candles": [candle(d) for d in days]} for i in range(5)}

    def fake(path: str, token: str) -> bytes:
        if path == "/market/instruments?source=equity":
            return master.encode()
        assert path.startswith("/market/historical/1day?")
        return json.dumps(dict(success=True, data=data)).encode()

    monkeypatch.setattr(feed, "fetch", fake)
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(cli, "secret", lambda: "mock-secret")
    store = tmp_path / "artifacts" / "datasets"
    data["NSE_700"]["candles"].pop()
    with pytest.raises(DataError, match="calendar"):
        cli.research(date(2025, 8, 1), advanced=advanced)
    assert not store.exists()
    data["NSE_700"]["candles"].append(candle(days[-1]))
    cli.research(date(2025, 8, 1), advanced=advanced)
    report = json.loads(next((store / "reports").glob("*.json")).read_bytes())
    if advanced:
        assert report["variants"] == 5 and report["plan"]["source"] == "private_csv"
        assert report["metrics"]["hold"]["1x"]["fills"] > 0
    else:
        assert report["stage"] == "validation" and report["locked"]
    with closing(sqlite3.connect(store / "experiments.sqlite3")) as db:
        kinds = {r[0] for r in db.execute("SELECT kind FROM events")}
    assert "frozen" in kinds and not {"consumed", "exposed"} & kinds
    for p in tmp_path.rglob("*"):
        if p.is_file():
            assert b"mock-secret" not in p.read_bytes()


def test_practice_in_browser_is_offline_and_replayable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.setattr(feed, "fetch", lambda *a: pytest.fail("network"))
    monkeypatch.setattr(cli, "secret", lambda: pytest.fail("authentication"))
    assert cli.main([]) == 0
    first = capsys.readouterr().out
    assert "SIMULATED" in first and "71/71 sessions" in first and "final test locked" in first
    assert cli.main(["practice"]) == 0
    assert first == capsys.readouterr().out


def test_master_rejects_duplicate_or_incorrect_identity() -> None:
    head = b"EXCH,SECURITY_ID,TRADING_SYMBOL,SERIES,ISIN\n"
    valid = b"NSE,777,LAB-EQ,EQ,INE000000001\n"
    ids = {"INE000000001": "LAB"}
    assert feed.resolve(head + valid, ids) == {"INE000000001": "NSE_777"}
    for row in [
        valid + valid,
        valid.replace(b"NSE", b"BSE"),
        valid.replace(b"LAB", b"ALT"),
        valid.replace(b"777", b"abc"),
    ]:
        with pytest.raises(DataError):
            feed.resolve(head + row, ids)


def test_hidden_input_refuses_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    import warnings
    from getpass import GetPassWarning

    monkeypatch.delenv("CI", raising=False)
    for stream in (sys.stdin, sys.stderr):
        monkeypatch.setattr(stream, "isatty", lambda: True)

    def fallback(label: str) -> str:
        warnings.warn("unsafe", GetPassWarning, stacklevel=2)
        pytest.fail("password prompt fell back to echo")

    monkeypatch.setattr(cli, "getpass", fallback)
    with pytest.raises(DataError, match="cannot hide"):
        cli.secret()
