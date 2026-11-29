"""SQLite persistence for the world.

Tables:
  meta     key/value JSON: the world's persistent state and when it was last saved
  objects  every object in the world (starter meadow now; the turtle's creations later)
  events   append-only log of notable happenings; the raw material for his memory in M3
"""

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from .inner.art import Painting
from .sim.objects import WorldObject
from .sim.world import World, WorldEvent

SCHEMA_VERSION = 2

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS objects (
    id         TEXT PRIMARY KEY,
    kind       TEXT NOT NULL,
    x          REAL NOT NULL,
    z          REAL NOT NULL,
    rotation   REAL NOT NULL,
    scale      REAL NOT NULL,
    variant    INTEGER NOT NULL,
    created_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          REAL NOT NULL,          -- wall clock, unix seconds
    day         INTEGER NOT NULL,       -- game day
    time_of_day REAL NOT NULL,          -- game hour
    kind        TEXT NOT NULL,
    data        TEXT NOT NULL,          -- JSON
    importance  INTEGER NOT NULL DEFAULT 1  -- 1-10: how strongly he felt it
);
CREATE INDEX IF NOT EXISTS events_kind ON events(kind);
CREATE TABLE IF NOT EXISTS mood_log (
    hour        INTEGER PRIMARY KEY,    -- game hours since he was born
    day         INTEGER NOT NULL,
    time_of_day REAL NOT NULL,
    data        TEXT NOT NULL           -- JSON: mood, emotions, needs, what he was doing
);
CREATE TABLE IF NOT EXISTS paintings (
    id          TEXT PRIMARY KEY,
    seq         INTEGER NOT NULL,       -- order painted
    at          REAL NOT NULL,          -- wall clock
    day         INTEGER NOT NULL,
    time_of_day REAL NOT NULL,
    title       TEXT NOT NULL,
    subject     TEXT NOT NULL,
    skill       INTEGER NOT NULL,
    spec        TEXT NOT NULL,          -- JSON: how to draw it
    feelings    TEXT NOT NULL           -- JSON: how he felt while painting it
);
"""


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        # The runtime touches the DB only from its own event loop thread, but FastAPI's
        # TestClient may create the store on a different thread than it runs the loop on.
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(_SCHEMA)
        self._migrate()
        self._set_meta("schema_version", SCHEMA_VERSION)
        self.conn.commit()
        self._saved_objects_version: int | None = None

    def _migrate(self) -> None:
        """Bring databases from older versions up to date without losing anything."""
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(events)")}
        if "importance" not in cols:  # v1 -> v2
            self.conn.execute("ALTER TABLE events ADD COLUMN importance INTEGER NOT NULL DEFAULT 1")

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------ meta

    def _set_meta(self, key: str, value: Any) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )

    def _get_meta(self, key: str) -> Any:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return json.loads(row["value"]) if row else None

    # ------------------------------------------------------------------ world

    def load_world(self) -> tuple[World, float] | None:
        """Returns (world, saved_at unix seconds), or None if this is a brand new world."""
        data = self._get_meta("world")
        if data is None:
            return None
        rows = self.conn.execute("SELECT * FROM objects").fetchall()
        objects = [WorldObject(**dict(r)) for r in rows]
        world = World.from_dict(data, objects)
        self._saved_objects_version = world.objects_version
        return world, float(self._get_meta("saved_at") or time.time())

    def save_world(self, world: World, saved_at: float | None = None) -> None:
        with self.conn:
            self._set_meta("world", world.to_dict())
            self._set_meta("saved_at", saved_at if saved_at is not None else time.time())
            if world.objects_version != self._saved_objects_version:
                self.conn.execute("DELETE FROM objects")
                self.conn.executemany(
                    "INSERT INTO objects(id, kind, x, z, rotation, scale, variant, created_by) "
                    "VALUES(:id, :kind, :x, :z, :rotation, :scale, :variant, :created_by)",
                    [
                        {
                            "id": o.id,
                            "kind": o.kind,
                            "x": o.x,
                            "z": o.z,
                            "rotation": o.rotation,
                            "scale": o.scale,
                            "variant": o.variant,
                            "created_by": o.created_by,
                        }
                        for o in world.objects.values()
                    ],
                )
                self._saved_objects_version = world.objects_version

    # ------------------------------------------------------------------ events

    def append_events(self, events: list[WorldEvent], at: float | None = None) -> None:
        if not events:
            return
        now = at if at is not None else time.time()
        with self.conn:
            self.conn.executemany(
                "INSERT INTO events(at, day, time_of_day, kind, data, importance) "
                "VALUES(?, ?, ?, ?, ?, ?)",
                [
                    (now, e.day, e.time_of_day, e.kind, json.dumps(e.data), e.importance)
                    for e in events
                ],
            )

    def add_paintings(self, paintings: list[Painting], at: float | None = None) -> None:
        if not paintings:
            return
        now = at if at is not None else time.time()
        with self.conn:
            self.conn.executemany(
                "INSERT OR REPLACE INTO paintings"
                "(id, seq, at, day, time_of_day, title, subject, skill, spec, feelings) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        p.id,
                        int(p.id.rsplit("-", 1)[-1]),
                        now,
                        p.day,
                        p.time_of_day,
                        p.title,
                        p.subject,
                        p.skill,
                        json.dumps(p.spec),
                        json.dumps(p.feelings),
                    )
                    for p in paintings
                ],
            )

    def add_mood_samples(self, samples: list[dict[str, Any]]) -> None:
        if not samples:
            return
        with self.conn:
            self.conn.executemany(
                "INSERT OR REPLACE INTO mood_log(hour, day, time_of_day, data) VALUES(?, ?, ?, ?)",
                [(s["hour"], s["day"], s["time_of_day"], json.dumps(s)) for s in samples],
            )

    def mood_log(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT data FROM mood_log ORDER BY hour").fetchall()
        return [json.loads(r["data"]) for r in rows]

    def all_events(self) -> list[dict[str, Any]]:
        return list(reversed(self.recent_events(limit=-1)))

    def paintings(self, limit: int = 60) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM paintings ORDER BY seq DESC LIMIT ?", (limit,)
        ).fetchall()
        return [
            {
                "id": r["id"],
                "day": r["day"],
                "timeOfDay": r["time_of_day"],
                "title": r["title"],
                "subject": r["subject"],
                "skill": r["skill"],
                "spec": json.loads(r["spec"]),
                "feelings": json.loads(r["feelings"]),
            }
            for r in rows
        ]

    def recent_events(self, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [
            {
                "id": r["id"],
                "at": r["at"],
                "day": r["day"],
                "timeOfDay": r["time_of_day"],
                "kind": r["kind"],
                "data": json.loads(r["data"]),
                "importance": r["importance"],
            }
            for r in rows
        ]
