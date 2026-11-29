"""Things that exist in the world. The turtle's build tools (M5) will create these too."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Literal

from .mathutil import TAU, mulberry32
from .terrain import WORLD_RADIUS, is_near_pond

ObjectKind = Literal[
    "tree", "pine", "rock", "flower", "bush", "seed", "dresser", "easel", "bench", "shelter"
]

# How close the turtle stands to an object to interact with it.
INTERACT_RADIUS: dict[str, float] = {
    "tree": 1.1,
    "pine": 1.0,
    "rock": 0.9,
    "flower": 0.85,  # flower sits just under his nose
    "bush": 1.0,
    "seed": 0.7,
    "dresser": 0.8,
    "easel": 0.9,
    "bench": 0.7,
    "shelter": 0.3,
}

_SPACING: dict[str, float] = {"tree": 3.2, "pine": 2.8, "rock": 1.6, "flower": 0.5, "bush": 1.6}

_STARTER_PLAN: list[tuple[ObjectKind, int]] = [
    ("tree", 18),
    ("pine", 12),
    ("rock", 14),
    ("bush", 12),
    ("flower", 70),
]


@dataclass(slots=True)
class WorldObject:
    id: str
    kind: ObjectKind
    x: float
    z: float
    rotation: float
    scale: float
    variant: int
    # "nature" for the starter meadow, "turtle" for things he builds.
    created_by: str = "nature"

    def to_wire(self) -> dict[str, Any]:
        d = asdict(self)
        d["createdBy"] = d.pop("created_by")
        return d


# His dresser and easel, in the clear meadow at the middle of the world.
FURNITURE: list[tuple[str, ObjectKind, float, float]] = [
    ("dresser-1", "dresser", -2.0, 1.8),
    ("easel-1", "easel", 2.2, 1.6),
]


def ensure_furniture(objects: dict[str, WorldObject]) -> bool:
    """Add the dresser and easel if this world predates them. Returns True if anything changed."""
    changed = False
    for oid, kind, x, z in FURNITURE:
        if oid not in objects:
            facing = math.atan2(-x, -z)  # turned toward the middle of the meadow
            objects[oid] = WorldObject(oid, kind, x, z, facing, 1.0, 0, created_by="world")
            changed = True
    return changed


def generate_starter_world(seed: int = 42) -> list[WorldObject]:
    """The meadow before the turtle changes anything. Deterministic for a given seed."""
    rand = mulberry32(seed)
    objects: list[WorldObject] = []
    for kind, count in _STARTER_PLAN:
        placed = attempts = 0
        while placed < count and attempts < count * 50:
            attempts += 1
            angle = rand() * TAU
            max_r = 14.0 if kind == "flower" else WORLD_RADIUS - 2
            r = 3.5 + math.sqrt(rand()) * (max_r - 3.5)
            x, z = math.cos(angle) * r, math.sin(angle) * r
            if is_near_pond(x, z, 0.6 if kind == "flower" else 1.5):
                continue
            spacing = _SPACING[kind]
            if any(math.hypot(o.x - x, o.z - z) < max(_SPACING[o.kind], spacing) for o in objects):
                continue
            objects.append(
                WorldObject(
                    id=f"{kind}-{placed}",
                    kind=kind,
                    x=x,
                    z=z,
                    rotation=rand() * TAU,
                    scale=0.8 + rand() * 0.5,
                    variant=math.floor(rand() * 4),
                )
            )
            placed += 1
    return objects
