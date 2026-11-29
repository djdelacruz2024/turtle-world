"""Turtle World server: the authoritative home of the turtle's world (and, from M3, his mind)."""

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError

from .commands import apply, command_adapter
from .runtime import Runtime
from .store import Store

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "turtle.db"

# Only the local UI may connect. Stops any random website you visit from driving your turtle
# through your browser (cross-site WebSocket hijacking).
ALLOWED_ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}


def create_app(db_path: str | Path | None = None, tick_hz: float = 10.0) -> FastAPI:
    db = db_path or os.environ.get("TURTLE_DB_PATH") or DEFAULT_DB

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        store = Store(db)
        runtime = Runtime(store, tick_hz=tick_hz)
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

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        w = runtime().world
        return {"state": w.snapshot(), "objectCount": len(w.objects)}

    @app.get("/api/events")
    def events(limit: int = Query(50, ge=1, le=500)) -> list[dict[str, Any]]:
        return runtime().store.recent_events(limit)

    @app.get("/api/paintings")
    def paintings(limit: int = Query(60, ge=1, le=500)) -> list[dict[str, Any]]:
        """His gallery, newest first."""
        return runtime().store.paintings(limit)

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

    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
app = create_app()
