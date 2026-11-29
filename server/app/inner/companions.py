"""The other creatures who live in his world, and his friendships with them.

Each companion has its own simple life: a habitat, a daily schedule, and a shyness. Trust is
the friendship. It grows slowly from quiet time spent together, faster for bold creatures and
slower for shy ones, and fades only a little when they're apart. A shy rabbit that eventually
lets him sit close is a friendship he earned.

Companionship is how his need for company gets met. Unlike flowers, a friend doesn't get old:
time with a friend fills that need no matter how often he visits, and the joy of it grows as
trust grows.
"""

import math
import random
from dataclasses import asdict, dataclass
from typing import Any, Literal

from ..sim.mathutil import clamp, lerp
from ..sim.terrain import POND_RADIUS, POND_X, POND_Z, WATER_LEVEL, WORLD_RADIUS, height_at

Species = Literal["frog", "bird", "rabbit"]
State = Literal["idle", "moving", "fleeing", "hidden"]

FRIEND = 0.35  # trust at which they're friends
BEST_FRIEND = 0.75
TRUST_DECAY_PER_HOUR = 0.002  # after two days apart
TRUST_FLOOR_FRACTION = 0.5  # friends don't forget: trust never falls below half its peak


@dataclass(frozen=True, slots=True)
class SpeciesDef:
    label: str  # how the HUD refers to one of them
    shyness: float  # 0 bold .. 1 very shy
    speed: float
    flee_speed: float
    affinity: float  # how much time together fills his need for company
    hop: bool


SPECIES: dict[str, SpeciesDef] = {
    "frog": SpeciesDef("the frog", 0.3, 0.6, 1.6, 0.9, True),
    "bird": SpeciesDef("a songbird", 0.6, 3.5, 6.0, 1.0, False),
    "rabbit": SpeciesDef("the rabbit", 0.85, 1.6, 4.5, 1.15, True),
}


def is_active(species: str, t: float) -> bool:
    """When each one is out and about."""
    match species:
        case "frog":
            return True
        case "bird":
            return 6 <= t < 20  # roosting at night
        case "rabbit":
            return 5 <= t < 11 or 16 <= t < 21.5  # dawn and dusk; in the burrow otherwise
    return True


@dataclass(slots=True)
class Companion:
    id: str
    species: Species
    x: float
    z: float
    home_x: float
    home_z: float
    trust: float = 0.05
    peak_trust: float = 0.05
    hours_since_visit: float = 0.0
    state: State = "idle"
    target_x: float = 0.0
    target_z: float = 0.0
    timer: float = 0.0  # real seconds until the next move
    perch: float = 0.0  # height above ground (birds in trees)

    @property
    def spec(self) -> SpeciesDef:
        return SPECIES[self.species]

    def level(self) -> str:
        if self.trust >= BEST_FRIEND:
            return "best friend"
        if self.trust >= FRIEND:
            return "friend"
        return "acquaintance"

    def comfort_distance(self, turtle_speed: float) -> float:
        """How close he can come before it gets nervous."""
        d = lerp(4.5, 0.5, self.trust) * (0.4 + self.spec.shyness)
        return d * (1.8 if turtle_speed > 1.5 else 1.0)

    def to_wire(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "species": self.species,
            "x": round(self.x, 3),
            "z": round(self.z, 3),
            "perch": round(self.perch, 3),
            "state": self.state,
            "trust": round(self.trust, 3),
            "level": self.level(),
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------- habitats


def _pond_edge(rng: random.Random) -> tuple[float, float]:
    a, r = rng.uniform(0, math.tau), POND_RADIUS * rng.uniform(0.55, 0.75)
    return POND_X + math.cos(a) * r, POND_Z + math.sin(a) * r


def _meadow_edge(rng: random.Random, near: tuple[float, float]) -> tuple[float, float]:
    for _ in range(20):
        x = near[0] + rng.uniform(-5, 5)
        z = near[1] + rng.uniform(-5, 5)
        if math.hypot(x, z) < WORLD_RADIUS - 3 and height_at(x, z) > WATER_LEVEL + 0.2:
            return x, z
    return near


def _tree_spots(trees: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    return trees or [(5.0, 8.0, 1.0)]


def spawn_companions(
    rng: random.Random, trees: list[tuple[float, float, float]]
) -> dict[str, Companion]:
    """The neighbors he starts with: a frog, two songbirds, a rabbit."""
    out: dict[str, Companion] = {}
    fx, fz = _pond_edge(rng)
    out["frog-1"] = Companion("frog-1", "frog", fx, fz, POND_X, POND_Z)
    spots = _tree_spots(trees)
    for i in (1, 2):
        tx, tz, s = rng.choice(spots)
        out[f"bird-{i}"] = Companion(f"bird-{i}", "bird", tx, tz, tx, tz, perch=2.2 * s)
    a = rng.uniform(0, math.tau)
    hx, hz = math.cos(a) * 18, math.sin(a) * 18
    out["rabbit-1"] = Companion("rabbit-1", "rabbit", hx, hz, hx, hz)
    return out


# ---------------------------------------------------------------------- living


def update_companion(
    c: Companion,
    *,
    dt: float,
    hours: float,
    t: float,
    rng: random.Random,
    turtle: tuple[float, float],
    turtle_speed: float,
    trees: list[tuple[float, float, float]],
) -> None:
    # Friendship fades a little when they haven't seen each other in a while.
    c.hours_since_visit += hours
    if c.hours_since_visit > 48:
        floor = c.peak_trust * TRUST_FLOOR_FRACTION
        c.trust = max(floor, c.trust - TRUST_DECAY_PER_HOUR * hours)

    if not is_active(c.species, t):
        c.state = "hidden"
        c.x, c.z = c.home_x, c.home_z
        return
    if c.state == "hidden":
        c.state, c.timer = "idle", rng.uniform(1, 4)

    dx, dz = c.x - turtle[0], c.z - turtle[1]
    dist = math.hypot(dx, dz)
    if (
        c.state != "fleeing"
        and turtle_speed > 0.3
        and dist < c.comfort_distance(turtle_speed)
        and c.trust < BEST_FRIEND
    ):
        # Too close, too fast: off it goes.
        away = (dx / (dist or 1), dz / (dist or 1))
        run = rng.uniform(3, 6)
        c.target_x, c.target_z = c.x + away[0] * run, c.z + away[1] * run
        if c.species == "frog":
            c.target_x, c.target_z = _pond_edge(rng)
        c.state = "fleeing"

    if c.state in ("moving", "fleeing"):
        speed = c.spec.flee_speed if c.state == "fleeing" else c.spec.speed
        tx, tz = c.target_x - c.x, c.target_z - c.z
        d = math.hypot(tx, tz)
        step = speed * dt
        if d <= step:
            c.x, c.z = c.target_x, c.target_z
            c.state, c.timer = "idle", rng.uniform(4, 14)
        else:
            c.x += tx / d * step
            c.z += tz / d * step
        if c.species == "bird":
            c.perch = lerp(c.perch, 1.6 if d > 1 else c.perch, 0.1)
        return

    c.timer -= dt
    if c.timer > 0:
        return
    # Time for a little wander within its habitat.
    if c.species == "frog":
        c.target_x, c.target_z = _pond_edge(rng)
    elif c.species == "bird":
        tx, tz, s = rng.choice(_tree_spots(trees))
        c.target_x, c.target_z = tx, tz
        c.home_x, c.home_z = tx, tz  # roosts wherever it last perched
        c.perch = 2.2 * s
    else:
        c.target_x, c.target_z = _meadow_edge(rng, (c.home_x, c.home_z))
    c.target_x = clamp(c.target_x, -WORLD_RADIUS, WORLD_RADIUS)
    c.target_z = clamp(c.target_z, -WORLD_RADIUS, WORLD_RADIUS)
    c.state = "moving"


def befriend(c: Companion, hours: float, calm: float) -> str | None:
    """Quiet time together builds trust. Returns a new friendship level if one was reached."""
    before = c.level()
    rate = 0.1 * (1 - 0.6 * c.spec.shyness) * (0.6 + 0.4 * calm)
    c.trust = clamp(c.trust + rate * hours * (1 - c.trust), 0.0, 1.0)
    c.peak_trust = max(c.peak_trust, c.trust)
    c.hours_since_visit = 0.0
    after = c.level()
    return after if after != before else None
