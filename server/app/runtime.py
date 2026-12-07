"""Runs the world on a timer, saves it, and streams it to connected browsers."""

import asyncio
import contextlib
import logging
import time
from typing import Any

from fastapi import WebSocket

from .brain.brain import Brain
from .sim.objects import generate_starter_world
from .sim.world import World
from .store import Store

log = logging.getLogger("turtle.runtime")


class Runtime:
    def __init__(
        self,
        store: Store,
        tick_hz: float = 10.0,
        save_every: float = 5.0,
        brain: Brain | None = None,
    ) -> None:
        self.store = store
        self.tick_hz = tick_hz
        self.save_every = save_every
        self.clients: set[WebSocket] = set()
        self._task: asyncio.Task[None] | None = None
        self._objects_sent = -1
        self.world = self._load_or_create()
        self.brain = brain
        if brain:
            brain.attach(self.world)

    def _load_or_create(self) -> World:
        loaded = self.store.load_world()
        if loaded is None:
            world = World(generate_starter_world())
            world.log_event("born")
            log.info("created a new world")
        else:
            world, saved_at = loaded
            world.catch_up(time.time() - saved_at)
            log.info("loaded world: day %s %.2fh", world.day, world.time_of_day)
        self._persist(world)
        return world

    def _persist(self, world: World) -> None:
        self.store.append_events(world.drain_events())
        self._flush_paintings(world)
        self.store.save_world(world)

    def _flush_paintings(self, world: World) -> None:
        if world.pending_paintings:
            self.store.add_paintings(world.pending_paintings)
            world.pending_paintings = []
        if world.pending_mood_samples:
            self.store.add_mood_samples(world.pending_mood_samples)
            world.pending_mood_samples = []

    def save(self) -> None:
        self._persist(self.world)

    # ------------------------------------------------------------------ loop

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="world-loop")

    def snapshot(self) -> dict[str, Any]:
        """The world's snapshot plus how his mind is running (and what it has cost)."""
        snap = self.world.snapshot()
        snap["mind"] = (
            self.brain.view()
            if self.brain
            else {"status": "instincts only (no API key)", "spentToday": 0, "spentMonth": 0}
        )
        return snap

    async def stop(self) -> None:
        if self.brain:
            await self.brain.stop()
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        self.save()

    async def _loop(self) -> None:
        last = last_save = time.monotonic()
        while True:
            await asyncio.sleep(1 / self.tick_hz)
            now = time.monotonic()
            dt = min(now - last, 0.25)  # don't teleport after a stall
            last = now
            try:
                self.world.tick(dt)
                self.store.append_events(self.world.drain_events())
                self._flush_paintings(self.world)
                if self.brain:
                    self.brain.step(self.world)
                if now - last_save >= self.save_every:
                    self.save()
                    last_save = now
                await self.broadcast()
            except Exception:  # keep the world alive; one bad tick shouldn't kill it
                log.exception("tick failed")

    # ------------------------------------------------------------------ clients

    async def broadcast(self) -> None:
        if not self.clients:
            return
        messages: list[dict[str, Any]] = []
        if self.world.objects_version != self._objects_sent:
            messages.append(self.world.objects_message())
            self._objects_sent = self.world.objects_version
        messages.append(self.snapshot())
        for ws in list(self.clients):
            try:
                for m in messages:
                    await ws.send_json(m)
            except Exception:
                self.clients.discard(ws)

    async def welcome(self, ws: WebSocket) -> None:
        """Send a new client everything it needs to draw the world."""
        await ws.send_json(self.world.objects_message())
        await ws.send_json(self.snapshot())
        self.clients.add(ws)
