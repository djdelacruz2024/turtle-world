"""The authoritative world: clock, weather, the turtle's body, and the objects around him.

Everything here is plain, synchronous, and deterministic given an RNG, so it is easy to test.
The runtime (app/runtime.py) ticks it on a timer, persists it, and streams it to browsers.
"""

import math
import random
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from .mathutil import approach
from .motion import MoveIntent, TurtleBody, Vec2, step_body
from .objects import INTERACT_RADIUS, WorldObject
from .weather import OVERCAST, Weather, is_night, next_weather

Expression = Literal["content", "happy", "curious", "sleepy", "surprised"]
EmoteKind = Literal["hop", "sniff", "lookUp", "nod"]

EMOTE_DURATION: dict[str, float] = {"hop": 0.7, "sniff": 2.0, "lookUp": 2.2, "nod": 1.4}

# One game hour per real minute.
REAL_TIME_SCALE = 1 / 60
# Manual driving stops if the browser stops refreshing the input (e.g. tab closed mid-drive).
DRIVE_TIMEOUT = 0.5
DRIVEN = "Being driven by you"

_REACTIONS: dict[str, tuple[EmoteKind, Expression, str]] = {
    "flower": ("sniff", "happy", "Smelling a flower"),
    "tree": ("lookUp", "curious", "Looking up at a tree"),
    "pine": ("lookUp", "curious", "Admiring a pine"),
    "rock": ("nod", "curious", "Inspecting a rock"),
    "bush": ("hop", "happy", "Bouncing by a bush"),
}
_REACTION_LINES = {line for _, _, line in _REACTIONS.values()}


@dataclass(slots=True)
class Emote:
    kind: EmoteKind
    elapsed: float = 0.0
    duration: float = 1.0


@dataclass(slots=True)
class DriveInput:
    forward: float = 0.0
    turn: float = 0.0
    run: bool = False

    @property
    def active(self) -> bool:
        return self.forward != 0 or self.turn != 0


@dataclass(slots=True)
class WorldEvent:
    """Something notable that happened. Stored in SQLite; becomes the turtle's memory stream."""

    kind: str
    day: int
    time_of_day: float
    data: dict[str, Any] = field(default_factory=dict)


class World:
    def __init__(self, objects: list[WorldObject], rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()

        self.day = 1
        self.time_of_day = 8.0
        self.time_scale = REAL_TIME_SCALE

        self.weather: Weather = "clear"
        self.auto_weather = True
        self.overcast = 0.0
        self.hours_until_weather_change = 3.0

        self.body = TurtleBody(heading=0.6)
        self.target: Vec2 | None = None
        self.interact_with: str | None = None
        self.activity = "Waking up in the meadow"

        self.expression_override: Expression | None = None
        self.expression_timer = 0.0
        self.emote: Emote | None = None

        self.drive = DriveInput()
        self.drive_remaining = 0.0

        self.objects: dict[str, WorldObject] = {o.id: o for o in objects}
        self.objects_version = 1
        self.pending_events: list[WorldEvent] = []

    # ------------------------------------------------------------------ simulation

    def tick(self, dt: float) -> None:
        self._advance_clock(dt * self.time_scale)
        self._advance_weather(dt)

        if self.drive_remaining > 0:
            self.drive_remaining -= dt
            if self.drive_remaining <= 0:
                self.drive = DriveInput()
        manual = self.drive.active
        if manual:
            self.target = None
            self.interact_with = None

        intent = MoveIntent(self.drive.forward, self.drive.turn, self.drive.run, self.target)
        self.body, arrived = step_body(self.body, intent, dt)

        if self.emote:
            self.emote.elapsed += dt
            if self.emote.elapsed >= self.emote.duration:
                self.emote = None
                if self.activity in _REACTION_LINES and self.target is None:
                    self.activity = "Resting"
        if self.expression_override:
            self.expression_timer -= dt
            if self.expression_timer <= 0:
                self.expression_override = None

        if arrived:
            self._on_arrival()
        elif manual:
            self.activity = DRIVEN
        elif self.activity == DRIVEN and self.body.action == "idle":
            self.activity = "Resting"

    def _advance_clock(self, hours: float) -> None:
        self.time_of_day += hours
        while self.time_of_day >= 24:
            self.time_of_day -= 24
            self.day += 1
            self.log_event("new_day")

    def _advance_weather(self, dt: float) -> None:
        if self.auto_weather:
            self.hours_until_weather_change -= dt * self.time_scale
            if self.hours_until_weather_change <= 0:
                new = next_weather(self.weather, self.rng.random())
                if new != self.weather:
                    self.log_event("weather_changed", before=self.weather, after=new)
                self.weather = new
                self.hours_until_weather_change = 2 + self.rng.random() * 3
        self.overcast = approach(self.overcast, OVERCAST[self.weather], dt * 0.12)

    def _on_arrival(self) -> None:
        self.target = None
        obj = self.objects.get(self.interact_with) if self.interact_with else None
        self.interact_with = None
        if obj is None:
            self.activity = "Resting"
            self.log_event("arrived", x=round(self.body.x, 2), z=round(self.body.z, 2))
            return
        emote, expression, line = _REACTIONS[obj.kind]
        self.play_emote(emote, force=True)
        self.show_expression(expression, 4.0)
        self.activity = line
        self.log_event("interacted", object_id=obj.id, kind=obj.kind)

    def log_event(self, kind: str, /, **data: Any) -> None:
        self.pending_events.append(WorldEvent(kind, self.day, round(self.time_of_day, 3), data))

    def drain_events(self) -> list[WorldEvent]:
        events, self.pending_events = self.pending_events, []
        return events

    def catch_up(self, seconds_away: float) -> None:
        """The server was off. Time kept passing in the world; he was asleep."""
        if seconds_away <= 0:
            return
        game_hours = seconds_away * REAL_TIME_SCALE if self.time_scale > 0 else 0.0
        self._advance_clock(game_hours)
        self.drive = DriveInput()
        self.emote = None
        self.body.speed = 0.0
        self.body.action = "idle"
        self.activity = "Just woke up"
        self.log_event("woke_up", seconds_away=round(seconds_away), game_hours=round(game_hours, 2))

    # ------------------------------------------------------------------ commands

    def walk_to(self, x: float, z: float) -> None:
        self.target = Vec2(x, z)
        self.interact_with = None
        self.activity = "Wandering"

    def visit(self, object_id: str) -> bool:
        obj = self.objects.get(object_id)
        if obj is None:
            return False
        # Stop just short of the object, on the side he's coming from.
        dx, dz = self.body.x - obj.x, self.body.z - obj.z
        d = math.hypot(dx, dz) or 1.0
        r = INTERACT_RADIUS[obj.kind] * obj.scale
        self.target = Vec2(obj.x + dx / d * r, obj.z + dz / d * r)
        self.interact_with = obj.id
        self.activity = f"Heading to a {obj.kind}"
        return True

    def set_drive(self, forward: float, turn: float, run: bool) -> None:
        self.drive = DriveInput(forward, turn, run)
        self.drive_remaining = DRIVE_TIMEOUT if self.drive.active else 0.0

    def play_emote(self, kind: EmoteKind, force: bool = False) -> None:
        if self.emote and not force:
            return
        self.emote = Emote(kind, 0.0, EMOTE_DURATION[kind])

    def show_expression(self, expression: Expression, seconds: float = 4.0) -> None:
        self.expression_override = expression
        self.expression_timer = seconds

    def set_weather(self, weather: Weather, instant: bool = False) -> None:
        self.weather = weather
        self.auto_weather = False
        if instant:
            self.overcast = OVERCAST[weather]

    # ------------------------------------------------------------------ views

    def expression(self) -> Expression:
        if self.expression_override:
            return self.expression_override
        return "sleepy" if is_night(self.time_of_day) and self.body.action == "idle" else "content"

    def snapshot(self) -> dict[str, Any]:
        """What the browser needs to render this instant."""
        return {
            "type": "state",
            "day": self.day,
            "timeOfDay": self.time_of_day,
            "timeScale": self.time_scale,
            "weather": self.weather,
            "autoWeather": self.auto_weather,
            "overcast": self.overcast,
            "body": asdict(self.body),
            "target": asdict(self.target) if self.target else None,
            "emote": asdict(self.emote) if self.emote else None,
            "expression": self.expression(),
            "activity": self.activity,
        }

    def objects_message(self) -> dict[str, Any]:
        return {
            "type": "objects",
            "version": self.objects_version,
            "objects": [o.to_wire() for o in self.objects.values()],
        }

    # ------------------------------------------------------------------ persistence

    def to_dict(self) -> dict[str, Any]:
        """Persistent state (objects are stored separately in their own table)."""
        return {
            "day": self.day,
            "time_of_day": self.time_of_day,
            "time_scale": self.time_scale,
            "weather": self.weather,
            "auto_weather": self.auto_weather,
            "overcast": self.overcast,
            "hours_until_weather_change": self.hours_until_weather_change,
            "body": asdict(self.body),
            "target": asdict(self.target) if self.target else None,
            "interact_with": self.interact_with,
            "activity": self.activity,
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], objects: list[WorldObject], rng: random.Random | None = None
    ) -> "World":
        w = cls(objects, rng)
        w.day = data["day"]
        w.time_of_day = data["time_of_day"]
        w.time_scale = data["time_scale"]
        w.weather = data["weather"]
        w.auto_weather = data["auto_weather"]
        w.overcast = data["overcast"]
        w.hours_until_weather_change = data["hours_until_weather_change"]
        w.body = TurtleBody(**data["body"])
        w.target = Vec2(**data["target"]) if data.get("target") else None
        w.interact_with = data.get("interact_with")
        w.activity = data.get("activity", w.activity)
        return w
