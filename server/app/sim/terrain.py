"""Terrain shape. Must match client/src/sim/terrain.ts exactly (see tests/test_parity.py)."""

import math

from .mathutil import smoothstep

WORLD_RADIUS = 28.0
WATER_LEVEL = -0.3
POND_X, POND_Z, POND_RADIUS, POND_DEPTH = 7.0, -3.0, 4.5, 1.1


def height_at(x: float, z: float) -> float:
    r = math.hypot(x, z)
    d_pond = math.hypot(x - POND_X, z - POND_Z)

    hills = (
        0.45 * math.sin(x * 0.17) * math.cos(z * 0.13)
        + 0.25 * math.sin(x * 0.31 + 1.3) * math.sin(z * 0.27 + 0.4)
        + 0.1 * math.sin((x + z) * 0.6)
    )
    meadow = smoothstep(3, 10, r)
    near_pond = smoothstep(POND_RADIUS, POND_RADIUS + 4, d_pond)
    edge = smoothstep(WORLD_RADIUS - 4, WORLD_RADIUS + 8, r) * 3

    u = d_pond / POND_RADIUS
    bowl = POND_DEPTH * (1 - u * u) ** 2 if u < 1 else 0.0

    return hills * meadow * near_pond + edge - bowl


def ground_y(x: float, z: float) -> float:
    """Where the turtle's feet rest: the ground, or floating at the pond surface."""
    return max(height_at(x, z), WATER_LEVEL - 0.22)


def is_near_pond(x: float, z: float, margin: float = 0.8) -> bool:
    return math.hypot(x - POND_X, z - POND_Z) < POND_RADIUS + margin


def is_in_water(x: float, z: float) -> bool:
    return height_at(x, z) < WATER_LEVEL
