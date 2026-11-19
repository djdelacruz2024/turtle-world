"""Small math helpers mirrored from client/src/sim/math.ts."""

import math
from collections.abc import Callable

TAU = math.pi * 2
_U32 = 0xFFFFFFFF


def clamp(v: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, v))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def approach(current: float, target: float, max_delta: float) -> float:
    """Move `current` toward `target` by at most `max_delta`."""
    if abs(target - current) <= max_delta:
        return target
    return current + math.copysign(max_delta, target - current)


def wrap_angle(a: float) -> float:
    """Wrap an angle to (-pi, pi]."""
    r = math.fmod(a, TAU)
    if r > math.pi:
        r -= TAU
    if r <= -math.pi:
        r += TAU
    return r


def _imul(a: int, b: int) -> int:
    return (a * b) & _U32


def mulberry32(seed: int) -> Callable[[], float]:
    """Bit-exact port of the JS mulberry32 PRNG, so both sides can generate identical worlds."""
    s = seed & _U32

    def rand() -> float:
        nonlocal s
        s = (s + 0x6D2B79F5) & _U32
        t = _imul(s ^ (s >> 15), 1 | s)
        t = ((t + _imul(t ^ (t >> 7), 61 | t)) & _U32) ^ t
        return ((t ^ (t >> 14)) & _U32) / 4294967296

    return rand
