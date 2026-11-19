"""Weather as a Markov chain. The client only renders `overcast`; the server decides."""

import math
from typing import Literal

Weather = Literal["clear", "cloudy", "rain"]

OVERCAST: dict[str, float] = {"clear": 0.0, "cloudy": 0.45, "rain": 0.85}

_TRANSITIONS: dict[str, list[tuple[Weather, float]]] = {
    "clear": [("clear", 0.6), ("cloudy", 0.4)],
    "cloudy": [("clear", 0.35), ("cloudy", 0.35), ("rain", 0.3)],
    "rain": [("cloudy", 0.6), ("rain", 0.4)],
}


def next_weather(current: Weather, r: float) -> Weather:
    """One Markov step. Never jumps straight between clear and rain. `r` is uniform in [0, 1)."""
    acc = 0.0
    for w, p in _TRANSITIONS[current]:
        acc += p
        if r < acc:
            return w
    return current


def sun_elevation(t: float) -> float:
    """1 at noon, 0 at 6:00 and 18:00, -1 at midnight. Mirrors client/src/sim/clock.ts."""
    return math.sin(((t - 6) / 12) * math.pi)


def is_night(t: float) -> bool:
    return sun_elevation(t) < -0.1
