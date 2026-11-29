"""What he wears, and why.

He picks an outfit at his dresser: a hat, maybe glasses, maybe a scarf. Each item has a feel
(sunny, cozy, rainy, festive), and he chooses by weather, mood, and taste. Like everything
else, a new item is exciting at first and then just becomes "his". He learns which ones he
likes (taste), and his favorite becomes a comfort.

Some items start locked. He can make the flower crown himself once he's a good gardener; the
others are things he can ask for (requests).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from ..sim.weather import is_night

if TYPE_CHECKING:
    from ..sim.world import World

Slot = Literal["hat", "face", "neck"]


@dataclass(frozen=True, slots=True)
class Item:
    id: str
    slot: Slot
    label: str
    feel: str  # sunny | cozy | rainy | festive | smart | pretty
    starts_unlocked: bool = True


ITEMS: dict[str, Item] = {
    i.id: i
    for i in [
        Item("straw_hat", "hat", "straw hat", "sunny"),
        Item("beanie", "hat", "knit beanie", "cozy"),
        Item("rain_hood", "hat", "rain hood", "rainy"),
        Item("flower_crown", "hat", "flower crown", "pretty", starts_unlocked=False),
        Item("party_hat", "hat", "party hat", "festive", starts_unlocked=False),
        Item("round_glasses", "face", "round glasses", "smart", starts_unlocked=False),
        Item("scarf", "neck", "striped scarf", "cozy", starts_unlocked=False),
    ]
}
SLOTS: tuple[Slot, ...] = ("hat", "face", "neck")


def starting_wardrobe() -> list[str]:
    return [i.id for i in ITEMS.values() if i.starts_unlocked]


def _fit(world: World, item: Item) -> float:
    """How well an item suits the moment."""
    e = world.inner.emotions
    raining = world.weather == "rain" and world.overcast > 0.6
    cold = is_night(world.time_of_day) or world.overcast > 0.5
    sunny = not cold and world.overcast < 0.3
    return {
        "rainy": 1.2 if raining else -0.6,
        "sunny": 0.5 if sunny else -0.2,
        "cozy": 0.4 if cold else 0.0,
        "festive": 0.8 * max(e.joy, e.pride) - 0.2,
        "pretty": 0.3 + 0.3 * e.joy,
        "smart": 0.2 + 0.3 * e.curiosity,
    }[item.feel]


def choose_outfit(world: World) -> dict[str, str | None]:
    """Pick something for each slot (or nothing), weighing fit, taste, and freshness."""
    inner, now, rng = world.inner, world.game_hours, world.rng
    outfit: dict[str, str | None] = {}
    for slot in SLOTS:
        options: list[tuple[str | None, float]] = [(None, 0.15 if slot == "hat" else 0.35)]
        for item_id in world.wardrobe:
            item = ITEMS[item_id]
            if item.slot != slot:
                continue
            key = f"wear:{item_id}"
            score = (
                _fit(world, item)
                + 0.5 * inner.tastes.get(key, 1.0)
                + 0.4 * inner.familiarity.novelty(key, now)
            )
            options.append((item_id, score))
        best = max(s for _, s in options)
        weights = [math.exp((s - best) / 0.15) for _, s in options]
        outfit[slot] = rng.choices([o for o, _ in options], weights=weights, k=1)[0]
    return outfit


def wear(world: World, outfit: dict[str, str | None]) -> float:
    """Put it on. Returns how fresh the outfit felt (0..1), which shapes how good it felt."""
    inner, now = world.inner, world.game_hours
    worn = [i for i in outfit.values() if i]
    freshness = (
        sum(inner.familiarity.novelty(f"wear:{i}", now) for i in worn) / len(worn) if worn else 0.3
    )
    for i in worn:
        inner.familiarity.bump(f"wear:{i}", now)
    # Wearing a favorite is comforting, even when it's no longer new.
    favorite = max((inner.tastes.get(f"wear:{i}", 1.0) for i in worn), default=1.0)
    inner.needs.add(comfort=0.05 * favorite)
    if outfit != world.outfit:
        inner.emotions.add(pride=0.08)
    world.outfit = outfit
    return freshness


def learn_item_taste(world: World, outfit: dict[str, str | None], felt: float) -> None:
    """How it felt teaches him which items he likes."""
    for i in outfit.values():
        if i:
            key = f"wear:{i}"
            t = world.inner.tastes.get(key, 1.0)
            world.inner.tastes[key] = max(0.3, min(2.0, t * (1 + 0.1 * (felt - 0.5))))
