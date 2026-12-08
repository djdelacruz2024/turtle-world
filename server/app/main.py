"""Turtle World server: the authoritative home of the turtle's world (and, from M3, his mind)."""

import csv
import io
import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from .brain.brain import Brain
from .brain.client import BrainClient
from .brain.settings import BrainSettings
from .commands import apply, command_adapter
from .runtime import Runtime
from .store import Store

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "turtle.db"
# The built viewer (npm run build). When present, the server serves it, so one process runs it all.
CLIENT_DIST = Path(__file__).resolve().parents[2] / "client" / "dist"

log = logging.getLogger("turtle")

# Only the local UI may connect. Stops any random website you visit from driving your turtle
# through your browser (cross-site WebSocket hijacking).
# 5173: the dev viewer (npm run dev). 8000: the built viewer served by this server (run-turtle.cmd).
ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
}


class Decision(BaseModel):
    approve: bool
    message: str | None = Field(default=None, max_length=500)


def create_app(
    db_path: str | Path | None = None,
    tick_hz: float = 10.0,
    brain_settings: BrainSettings | None = None,
    brain_client: BrainClient | None = None,
    client_dist: Path | None = CLIENT_DIST,
) -> FastAPI:
    """`brain_settings` defaults to server/.env. Tests pass a fake client so nothing is spent."""
    db = db_path or os.environ.get("TURTLE_DB_PATH") or DEFAULT_DB

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = Store(db)
        settings = brain_settings or BrainSettings.load()
        brain = Brain(settings, store, brain_client)
        log.info("mind: %s (model %s)", brain.status(), brain.model)
        runtime = Runtime(store, tick_hz=tick_hz, brain=brain)
        app.state.runtime = runtime
        await runtime.start()
        try:
            yield
        finally:
            await runtime.stop()
            store.close()

    app = FastAPI(title="Turtle World", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(ALLOWED_ORIGINS),
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def runtime() -> Runtime:
        return app.state.runtime

    def local_only(request: Request) -> None:
        """Changes may only come from the local UI (blocks cross-site form posts)."""
        origin = request.headers.get("origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            raise HTTPException(403, "forbidden origin")

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/state")
    async def state() -> dict[str, Any]:
        w = runtime().world
        return {"state": w.snapshot(), "objectCount": len(w.objects)}

    @app.get("/api/events")
    async def events(limit: int = Query(50, ge=1, le=500)) -> list[dict[str, Any]]:
        return runtime().store.recent_events(limit)

    @app.get("/api/paintings")
    async def paintings(limit: int = Query(60, ge=1, le=500)) -> list[dict[str, Any]]:
        """His gallery, newest first."""
        return runtime().store.paintings(limit)

    @app.get("/api/requests")
    async def requests() -> list[dict[str, Any]]:
        """What he's asked for, newest first, with your answers."""
        return [r.to_wire() for r in reversed(runtime().world.requests)]

    @app.post("/api/requests/{request_id}/decision")
    async def decide(request_id: str, decision: Decision, request: Request) -> dict[str, Any]:
        local_only(request)
        rt = runtime()
        if error := rt.world.decide_request(request_id, decision.approve, decision.message):
            raise HTTPException(409 if "already" in error else 404, error)
        rt.save()
        return next(r.to_wire() for r in rt.world.requests if r.id == request_id)

    @app.get("/api/mind")
    async def mind() -> dict[str, Any]:
        """How his mind is running and what it has cost: today, this month, per call."""
        rt = runtime()
        view = rt.snapshot()["mind"]
        rows = rt.store.conn.execute(
            "SELECT at, kind, model, input_tokens, output_tokens, cache_read, cache_write, "
            "cost_usd FROM brain_usage ORDER BY id DESC LIMIT 50"
        ).fetchall()
        view["recentCalls"] = [dict(r) for r in rows]
        return view

    @app.get("/api/milestones")
    async def milestones() -> dict[str, Any]:
        return runtime().world.milestones

    @app.get("/api/export")
    async def export() -> dict[str, Any]:
        """Everything about his life, for research: one JSON document."""
        rt = runtime()
        rt.save()
        w = rt.world
        return {
            "exported_at": time.time(),
            "day": w.day,
            "game_hours": w.game_hours,
            "inner": w.inner.to_dict(w.game_hours),
            "companions": [c.to_dict() for c in w.companions.values()],
            "milestones": w.milestones,
            "counts": dict(w.counts),
            "wardrobe": w.wardrobe,
            "requests": [r.to_wire() for r in w.requests],
            "paintings": rt.store.paintings(limit=100000),
            "mood_log": rt.store.mood_log(),
            "events": rt.store.all_events(),
        }

    @app.get("/api/export/mood.csv", response_class=PlainTextResponse)
    async def export_mood_csv() -> str:
        """His feelings, one row per game hour: ready for a spreadsheet or pandas."""
        rows = runtime().store.mood_log()
        emotions = list(rows[0]["emotions"]) if rows else []
        needs = list(rows[0]["needs"]) if rows else []
        buf = io.StringIO()
        out = csv.writer(buf)
        out.writerow(["hour", "day", "time_of_day", "mood", "doing", "weather", *emotions, *needs])
        for r in rows:
            out.writerow(
                [r["hour"], r["day"], r["time_of_day"], r["mood"], r["doing"] or "", r["weather"]]
                + [r["emotions"][k] for k in emotions]
                + [r["needs"][k] for k in needs]
            )
        return buf.getvalue()

    @app.websocket("/ws")
    async def ws(websocket: WebSocket) -> None:
        origin = websocket.headers.get("origin")
        if origin is not None and origin not in ALLOWED_ORIGINS:
            await websocket.close(code=1008)
            return
        await websocket.accept()
        rt = runtime()
        await rt.welcome(websocket)
        try:
            while True:
                raw = await websocket.receive_json()
                try:
                    cmd = command_adapter.validate_python(raw)
                except ValidationError as e:
                    await websocket.send_json(
                        {"type": "error", "message": e.errors(include_url=False)[0]["msg"]}
                    )
                    continue
                if error := apply(rt.world, cmd):
                    await websocket.send_json({"type": "error", "message": error})
        except WebSocketDisconnect:
            pass
        finally:
            rt.clients.discard(websocket)

    # Last, so /api and /ws always win: everything else is the viewer, if it has been built.
    if client_dist is not None and (client_dist / "index.html").exists():
        app.mount("/", StaticFiles(directory=client_dist, html=True), name="viewer")

    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
app = create_app()
