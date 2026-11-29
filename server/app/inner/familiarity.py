"""How used to something he is. The heart of "the same thing gets old".

Every experience (an activity, an object, a place) has a familiarity value. Each time he does
it, familiarity goes up; time apart lets it fade. Novelty is what's left: high for new or
long-missed things, low for things he's done a lot lately, but never zero (simple pleasures
keep a floor).
"""

import math
from typing import Any

HALF_LIFE_HOURS = 18.0  # familiarity halves after 18 game hours apart
NOVELTY_FLOOR = 0.2  # a sunset is never worth nothing
SATURATION = 0.45  # how quickly repetition wears novelty down


class Familiarity:
    def __init__(self) -> None:
        # key -> (value at time t, t in total game hours)
        self._v: dict[str, tuple[float, float]] = {}

    def value(self, key: str, now: float) -> float:
        v, t = self._v.get(key, (0.0, now))
        return v * 0.5 ** (max(0.0, now - t) / HALF_LIFE_HOURS)

    def novelty(self, key: str, now: float, floor: float = NOVELTY_FLOOR) -> float:
        return floor + (1 - floor) * math.exp(-SATURATION * self.value(key, now))

    def bump(self, key: str, now: float, amount: float = 1.0) -> None:
        self._v[key] = (self.value(key, now) + amount, now)

    def forget(self, key: str) -> None:
        """Make something feel brand new again (e.g. new paints for an old hobby)."""
        self._v.pop(key, None)

    def to_dict(self, now: float) -> dict[str, float]:
        """Snapshot as {key: value now}, dropping memories that have faded to nothing."""
        return {k: round(v, 4) for k in self._v if (v := self.value(k, now)) > 0.01}

    @classmethod
    def from_dict(cls, data: dict[str, Any], now: float) -> "Familiarity":
        f = cls()
        f._v = {k: (float(v), now) for k, v in data.items()}
        return f
