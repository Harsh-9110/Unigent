from pathlib import Path

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.backtest.engine import run
from src.backtest.report import DEFAULT_CONFIG, settings
from src.data.market import load
from src.data.synthetic import generate
from src.execution.charges import Schedule
from src.strategy.interface import MovingAverage

BASE = "http://127.0.0.1:8000"


def test_engine_projection_comparison_retries_and_risk(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path), base_url=BASE) as client:
        bootstrap = client.get("/api/session").json()
        assert bootstrap["mode"] == "SIMULATED"
        headers = {"Origin": BASE, "X-Session": bootstrap["token"], "Idempotency-Key": "trial-1"}
        runs = client.get("/api/runs").json()["runs"]
        assert len(runs) == 2
        current = client.get("/api/runs/" + runs[0]["id"]).json()
        expected = run(
            load(generate(42)), MovingAverage(), settings(DEFAULT_CONFIG), charges=Schedule.read()
        )
        assert current["mode"] == "SIMULATED" and current["strategy"] == "MovingAverage"
        assert [int(p["equity"]) for p in current["curve"]] == [b.equity for b in expected.curve]
        assert current["fills"][-1]["fee"] == str(expected.fills[0].fee)
        assert current["positions"] and len(current["orders"]) == len(expected.orders)
        assert len(current["timeline"]) == sum(e.kind == "ORDER" for e in expected.events)
        trial = {"strategy": "hold", "shares": 12000, "cost": 2}
        res = client.post("/api/runs", headers=headers, json=trial)
        assert res.status_code == 200 and res.json()["rejections"][0]["reason"] == "MAX_ORDER"
        assert res.json() == client.post("/api/runs", headers=headers, json=trial).json()
        assert client.post("/api/runs", headers=headers, json={"strategy": "ma"}).status_code == 409
        assert len(client.get("/api/runs").json()["runs"]) == 3
        assert client.post("/api/runs", headers=headers, json={"cost": 3}).status_code == 422
        assert (
            client.post("/api/runs", headers=headers, json={"fast": 12, "slow": 5}).status_code
            == 422
        )
    with TestClient(create_app(tmp_path), base_url=BASE) as client:
        assert client.get("/api/runs").json()["runs"][0]["id"] == res.json()["id"]


def test_loopback_and_origin_checks(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path), base_url=BASE) as c:
        assert c.get("/api/session", headers={"host": "bad.example"}).status_code == 400
        assert c.post("/api/runs", json={}).status_code == 403
        token = c.get("/api/session").json()["token"]
        assert (
            c.post(
                "/api/runs",
                headers={
                    "Origin": "https://bad.example",
                    "X-Session": token,
                    "Idempotency-Key": "a",
                },
                json={},
            ).status_code
            == 403
        )
        assert c.get("/api/runs/not-found").status_code == 404


def test_paper_stream_kill_and_restart(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path), base_url=BASE) as c:
        token = c.get("/api/session").json()["token"]

        def command(action: str, key: str, seq: int) -> dict[str, object]:
            response = c.post(
                "/api/paper/" + action,
                json={"seq": seq},
                headers={"Origin": BASE, "X-Session": token, "Idempotency-Key": key},
            )
            assert response.status_code == 200, response.text
            return dict(response.json())

        with c.websocket_connect("ws://127.0.0.1:8000/api/stream", headers={"Origin": BASE}) as ws:
            assert ws.receive_json()["paper"]["cursor"] == 0
            first = command("step", "once", 0)
            assert first["cursor"] == 1
            assert ws.receive_json()["paper"] == first
            assert command("step", "once", 0) == first
            killed = command("kill", "stop", 0)
            assert killed["halt"] == "KILL" and killed["cursor"] == 1
            assert ws.receive_json()["paper"] == killed
            assert (
                c.post(
                    "/api/paper/step",
                    json={"seq": 0},
                    headers={"Origin": BASE, "X-Session": token, "Idempotency-Key": "old"},
                ).status_code
                == 409
            )
    with TestClient(create_app(tmp_path), base_url=BASE) as c:
        assert c.get("/api/paper").json() == killed


def test_demo_export_isolated_from_private_inputs(tmp_path: Path) -> None:
    import json

    import pytest

    from src.api.demo import export

    with pytest.MonkeyPatch.context() as env:
        env.setenv("INPUT", "examples/valid")
        env.setenv("STORE", str(tmp_path / "private"))
        export(tmp_path / "results.json")
    result = json.loads((tmp_path / "results.json").read_bytes())
    assert len(result["runs"]) == 2
    assert all(r["source"] == "synthetic" and r["mode"] == "SIMULATED" for r in result["runs"])
    assert not (tmp_path / "private").exists()
