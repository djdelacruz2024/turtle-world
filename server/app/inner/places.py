"""Places and the meaning they pick up.

The world is divided into cells. Good moments in a cell build attachment to it; the most
attached cells are his favorite places. He returns to them to rest, sleep, and feel better,
and they comfort him just by being there. Attachment fades only very slowly.
"""

import math
from typing import Any

CELL = 4.0
ATTACHMENT_HALF_LIFE_HOURS = 240.0  # ten game days


def cell_of(x: float, z: float) -> tuple[int, int]:
    return math.floor(x / CELL), math.floor(z / CELL)


def cell_key(x: float, z: float) -> str:
    i, j = cell_of(x, z)
    return f"cell:{i}:{j}"


def cell_center(key: str) -> tuple[float, float]:
    _, i, j = key.split(":")
    return (int(i) + 0.5) * CELL, (int(j) + 0.5) * CELL


class Places:
    def __init__(self) -> None:
        self._a: dict[str, tuple[float, float]] = {}

    def attachment(self, key: str, now: float) -> float:
        v, t = self._a.get(key, (0.0, now))
        return v * 0.5 ** (max(0.0, now - t) / ATTACHMENT_HALF_LIFE_HOURS)

    def add(self, key: str, now: float, amount: float) -> None:
        self._a[key] = (max(0.0, self.attachment(key, now) + amount), now)

    def favorites(self, now: float, n: int = 3) -> list[tuple[str, float]]:
        scored = [(k, self.attachment(k, now)) for k in self._a]
        scored = [s for s in scored if s[1] > 0.05]
        return sorted(scored, key=lambda s: -s[1])[:n]

    def home(self, now: float) -> str | None:
        fav = self.favorites(now, 1)
        return fav[0][0] if fav else None

    def to_dict(self, now: float) -> dict[str, float]:
        return {k: round(v, 4) for k in self._a if (v := self.attachment(k, now)) > 0.01}

    @classmethod
    def from_dict(cls, data: dict[str, Any], now: float) -> "Places":
        p = cls()
        p._a = {k: (float(v), now) for k, v in data.items()}
        return p
