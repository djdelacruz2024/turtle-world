"""Small surprises the world offers: things that are new by definition.

Butterflies by day, fireflies at dusk, shooting stars on clear nights, and the occasional
strange seed washed up by the pond. A bored turtle notices more of them.
"""

import math
import random
from dataclasses import asdict, dataclass
from typing import Any, Literal

from ..sim.terrain import POND_RADIUS, POND_X, POND_Z

SurpriseKind = Literal["butterfly", "fireflies", "shooting_star", "seed"]
MAX_ACTIVE = 4
MAX_SEEDS = 8  # until he can plant them (M5)


@dataclass(slots=True)
class Surprise:
    id: str
    kind: SurpriseKind
    x: float
    z: float
    expires: float  # total game hours
    seen: bool = False

    def to_wire(self) -> dict[str, Any]:
        d = asdict(self)
        del d["expires"]
        return d


def _rate(kind: SurpriseKind, t: float, overcast: float) -> float:
    """Expected spawns per game hour."""
    clear = overcast < 0.6
    match kind:
        case "butterfly":
            return 0.35 if 7 <= t < 18 and clear else 0.0
        case "fireflies":
            return 0.7 if 19.5 <= t < 23 and clear else 0.0
        case "shooting_star":
            return 0.3 if (t >= 21 or t < 4.5) and overcast < 0.3 else 0.0
        case "seed":
            return 0.025


def spawn(
    *,
    rng: random.Random,
    hours: float,
    now: float,
    time_of_day: float,
    overcast: float,
    boredom: float,
    active: list[Surprise],
    flower_spots: list[tuple[float, float]],
    turtle: tuple[float, float],
    next_id: int,
    seeds_on_ground: int = 0,
) -> list[Surprise]:
    """Roll for new surprises this tick."""
    if hours <= 0 or len(active) >= MAX_ACTIVE:
        return []
    new: list[Surprise] = []
    kinds: tuple[SurpriseKind, ...] = ("butterfly", "fireflies", "shooting_star", "seed")
    for kind in kinds:
        if kind == "fireflies" and any(s.kind == "fireflies" for s in active):
            continue
        if kind == "seed" and seeds_on_ground >= MAX_SEEDS:
            continue
        rate = _rate(kind, time_of_day, overcast) * (1 + boredom)
        if rate <= 0 or rng.random() >= 1 - math.exp(-rate * hours):
            continue
        sid = f"{kind}-{next_id + len(new)}"
        if kind == "butterfly" and flower_spots:
            fx, fz = rng.choice(flower_spots)
            s = Surprise(sid, kind, fx + rng.uniform(-1, 1), fz + rng.uniform(-1, 1), now + 1.5)
        elif kind == "fireflies":
            a = rng.uniform(0, math.tau)
            r = POND_RADIUS + 1.5
            s = Surprise(sid, kind, POND_X + math.cos(a) * r, POND_Z + math.sin(a) * r, now + 3)
        elif kind == "shooting_star":
            s = Surprise(sid, kind, turtle[0], turtle[1], now + 0.05)
        elif kind == "seed":
            a = rng.uniform(0, math.tau)
            r = POND_RADIUS + 0.4
            s = Surprise(sid, kind, POND_X + math.cos(a) * r, POND_Z + math.sin(a) * r, now + 48)
        else:
            continue
        new.append(s)
    return new
