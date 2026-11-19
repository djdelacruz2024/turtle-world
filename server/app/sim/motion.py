"""Turtle locomotion. heading 0 faces +z; forward = (sin h, cos h)."""

import math
from dataclasses import dataclass
from typing import Literal

from .mathutil import approach, clamp, wrap_angle
from .terrain import WORLD_RADIUS

Action = Literal["idle", "walk", "run"]

WALK_SPEED = 1.2
RUN_SPEED = 3.0
TURN_RATE = 2.6  # rad/s
ACCEL = 4.0  # units/s^2
ARRIVE_RADIUS = 0.15
RUN_DISTANCE = 8.0  # targets farther than this make him hurry


@dataclass(frozen=True, slots=True)
class Vec2:
    x: float
    z: float


@dataclass(slots=True)
class TurtleBody:
    x: float = 0.0
    z: float = 0.0
    heading: float = 0.0
    speed: float = 0.0
    action: Action = "idle"


@dataclass(frozen=True, slots=True)
class MoveIntent:
    forward: float = 0.0
    turn: float = 0.0
    run: bool = False
    target: Vec2 | None = None


def action_for(speed: float) -> Action:
    s = abs(speed)
    if s < 0.05:
        return "idle"
    return "run" if s > (WALK_SPEED + RUN_SPEED) / 2 else "walk"


def step_body(body: TurtleBody, intent: MoveIntent, dt: float) -> tuple[TurtleBody, bool]:
    """Advance the body by dt. Returns (new body, arrived at target)."""
    x, z, heading, speed = body.x, body.z, body.heading, body.speed
    desired = 0.0
    arrived = False

    if intent.forward != 0 or intent.turn != 0:
        heading += intent.turn * TURN_RATE * dt
        desired = intent.forward * (RUN_SPEED if intent.run else WALK_SPEED)
    elif intent.target is not None:
        dx = intent.target.x - x
        dz = intent.target.z - z
        dist = math.hypot(dx, dz)
        if dist < ARRIVE_RADIUS:
            arrived = True
        else:
            diff = wrap_angle(math.atan2(dx, dz) - heading)
            heading += clamp(diff, -TURN_RATE * dt, TURN_RATE * dt)
            cruise = RUN_SPEED if intent.run or dist > RUN_DISTANCE else WALK_SPEED
            align = max(0.0, math.cos(diff))  # turn in place before walking off
            desired = cruise * align * min(1.0, dist / 0.8)  # ease into the stop

    speed = approach(speed, desired, ACCEL * dt)
    x += math.sin(heading) * speed * dt
    z += math.cos(heading) * speed * dt

    r = math.hypot(x, z)
    if r > WORLD_RADIUS:
        x *= WORLD_RADIUS / r
        z *= WORLD_RADIUS / r

    return TurtleBody(x, z, wrap_angle(heading), speed, action_for(speed)), arrived
