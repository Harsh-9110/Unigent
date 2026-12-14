import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.api.app import create_app, local


def test_demo_blocks_private_initialization(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("STORE", str(tmp_path / "unwanted"))
    monkeypatch.setenv("INPUT", "examples/valid")
    with pytest.raises(RuntimeError, match="private"):
        create_app()
    monkeypatch.setenv("DEMO_MODE", "typo")
    with pytest.raises(ValueError, match="DEMO_MODE"):
        local()
    assert not (tmp_path / "unwanted").exists()


def test_demo_does_not_import_any_broker_or_build_an_api(tmp_path: Path) -> None:
    script = """
from fastapi.testclient import TestClient
from pathlib import Path
import sys
import src.api.app as api
api.PUBLIC=Path(sys.argv[1])
with TestClient(api.local(),base_url="http://127.0.0.1:8000") as client:
    assert client.get("/").status_code==200
    assert client.get("/index.html").status_code==200
    for route in ("/docs","/openapi.json","/api/session","/api/paper","/api/stream","/api/runs","/private.csv"):
        assert client.get(route).status_code==404
    for route in ("/","/api/runs","/api/paper/kill"):
        assert client.post(route).status_code in (404,405)
assert not any(name.startswith(("src.paper","src.api.paper","src.api.lab")) for name in sys.modules)
"""
    page = tmp_path / "index.html"
    page.write_text('<meta name="unigent-mode" content="SIMULATED"><div>test routing</div>')
    subprocess.run(
        [sys.executable, "-c", script, str(page)],
        check=True,
        env={**os.environ, "DEMO_MODE": "1", "SEED": "invalid", "INPUT": "nonexistent"},
    )


def test_deny_unmarked_artifact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    page = tmp_path / "index.html"
    page.write_text("private")
    monkeypatch.setattr("src.api.app.PUBLIC", page)
    monkeypatch.setenv("DEMO_MODE", "on")
    with pytest.raises(ValueError, match="unmarked"):
        local()
