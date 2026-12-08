import math
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import create_app

ORIGIN = {"origin": "http://localhost:5173"}


def next_of(ws: Any, kind: str, limit: int = 50) -> dict[str, Any]:
    for _ in range(limit):
        msg = ws.receive_json()
        if msg["type"] == kind:
            return msg
    raise AssertionError(f"no {kind} message")


def test_health(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        assert client.get("/api/health").json() == {"status": "ok"}


def test_websocket_streams_world_and_accepts_commands(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        with client.websocket_connect("/ws", headers=ORIGIN) as ws:
            objects = next_of(ws, "objects")
            assert len(objects["objects"]) > 80
            start = next_of(ws, "state")["body"]

            ws.send_json({"type": "walk_to", "x": 4, "z": 3})
            deadline = time.monotonic() + 5
            moved = 0.0
            while time.monotonic() < deadline and moved < 1:
                body = next_of(ws, "state")["body"]
                moved = math.hypot(body["x"] - start["x"], body["z"] - start["z"])
            assert moved >= 1


def test_invalid_commands_are_rejected_not_fatal(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        with client.websocket_connect("/ws", headers=ORIGIN) as ws:
            for bad in [
                {"type": "walk_to", "x": 1e9, "z": 0},
                {"type": "teleport"},
                {"type": "drive", "forward": 1, "turn": 0, "evil": True},
                {"type": "visit", "id": "nope"},
            ]:
                ws.send_json(bad)
                assert next_of(ws, "error")["message"]
            # still alive and streaming
            assert next_of(ws, "state")


def test_foreign_origin_is_refused(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db")) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws", headers={"origin": "https://evil.example"}) as ws:
                ws.receive_json()


def test_world_survives_server_restart(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    with TestClient(create_app(db)) as client:
        with client.websocket_connect("/ws", headers=ORIGIN) as ws:
            ws.send_json({"type": "set_autonomy", "enabled": False})
            ws.send_json({"type": "set_time_of_day", "hours": 15.5})
            ws.send_json({"type": "set_time_scale", "scale": 0})
            ws.send_json({"type": "walk_to", "x": -3, "z": 2})
            time.sleep(1.0)
        before = client.get("/api/state").json()["state"]

    with TestClient(create_app(db)) as client:
        after = client.get("/api/state").json()["state"]
        events = client.get("/api/events").json()

    assert after["timeOfDay"] == pytest.approx(before["timeOfDay"])  # paused: no catch-up
    assert after["body"]["x"] == pytest.approx(before["body"]["x"], abs=0.3)
    assert after["body"]["z"] == pytest.approx(before["body"]["z"], abs=0.3)
    assert any(e["kind"] == "woke_up" for e in events)


def test_server_serves_the_built_viewer_and_keeps_api_and_ws(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>Turtle World</title>")
    with TestClient(create_app(tmp_path / "t.db", client_dist=dist)) as client:
        assert "Turtle World" in client.get("/").text
        assert client.get("/api/health").json() == {"status": "ok"}
        with client.websocket_connect("/ws", headers={"origin": "http://localhost:8000"}) as ws:
            assert next_of(ws, "objects")["objects"]


def test_no_viewer_build_means_api_only(tmp_path: Path) -> None:
    with TestClient(create_app(tmp_path / "t.db", client_dist=tmp_path / "missing")) as client:
        assert client.get("/").status_code == 404
        assert client.get("/api/health").status_code == 200
