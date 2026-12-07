"""Things he can ask for, and when he'd want them.

He only asks for what he can't make himself, and only when something in his life makes him
want it: he's painted so much his paints feel tired, he's worn every hat, storms keep scaring
him. At most one open request at a time, with a few days' rest between asks.

You decide. A yes changes his world (the thing appears). A no is a small disappointment he
gets over. Either way you can write him a note, which he keeps as a memory. Notes don't change
his mood: he isn't a pet.

In M3b the AI brain will put these in his own words; for now the words come from templates
filled with his real numbers.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Literal

from .places import cell_center

if TYPE_CHECKING:
    from ..sim.world import World

ASK_COOLDOWN_HOURS = 72.0  # three game days between asks
REASK_AFTER_DECLINE_HOURS = 240.0  # ten days before asking for the same thing again


@dataclass(frozen=True, slots=True)
class Wish:
    id: str
    thing: str
    # Returns his reason (in words) if he wants this right now, else None.
    wants: Callable[[World], str | None]
    grant: Callable[[World], None]


def _wear_novelty(world: World) -> float:
    items = [i for i in world.wardrobe]
    nov = world.inner.familiarity.novelty
    return sum(nov(f"wear:{i}", world.game_hours) for i in items) / max(1, len(items))


def _wants_paints(w: World) -> str | None:
    n = w.counts.get("paint", 0)
    if n >= 8 and w.inner.familiarity.novelty("paint", w.game_hours) < 0.5:
        return f"I've painted {n} pictures with the same paints, and they're starting to feel tired. Could I have some new colors?"
    return None


def _grant_paints(w: World) -> None:
    w.unlocks.add("bright_paints")
    w.inner.familiarity.forget("paint")  # new colors make painting feel new again


def _wants_item(item: str, why: Callable[[World], str | None]) -> Callable[[World], str | None]:
    def wants(w: World) -> str | None:
        return None if item in w.wardrobe else why(w)

    return wants


def _grant_item(item: str) -> Callable[[World], None]:
    def grant(w: World) -> None:
        if item not in w.wardrobe:
            w.wardrobe.append(item)

    return grant


def _party_why(w: World) -> str | None:
    if w.counts.get("dress_up", 0) >= 6 and _wear_novelty(w) < 0.5:
        return "I've worn every hat I have, lots of times. Could I have a party hat? Some days feel like a party."
    return None


def _glasses_why(w: World) -> str | None:
    if w.counts.get("dress_up", 0) >= 10 and w.counts.get("explore", 0) >= 10:
        return "I like looking at things up close when I explore. Could I have a pair of glasses?"
    return None


def _scarf_why(w: World) -> str | None:
    if w.counts.get("stargaze", 0) >= 4 and w.counts.get("dress_up", 0) >= 4:
        return "Nights get chilly when I'm out stargazing. Could I have a scarf?"
    return None


def _home(w: World) -> tuple[float, float]:
    key = w.inner.places.home(w.game_hours)
    return cell_center(key) if key else (0.0, 0.0)


def _wants_bench(w: World) -> str | None:
    if "bench" in w.unlocks:
        return None
    if w.counts.get("rest", 0) >= 8 and w.inner.places.home(w.game_hours):
        return "I rest at my favorite spot a lot. Could I have a bench there?"
    return None


def _grant_bench(w: World) -> None:
    w.unlocks.add("bench")
    x, z = _home(w)
    w.add_object("bench-1", "bench", x + 0.8, z, math.atan2(-x, -z))


def _wants_shelter(w: World) -> str | None:
    if "shelter" in w.unlocks:
        return None
    if w.counts.get("shelter", 0) >= 3 and w.inner.personality.bravery < 0.6:
        return "Storms scare me, and the trees don't keep all the rain off. Could I have a little roof to hide under?"
    return None


def _grant_shelter(w: World) -> None:
    w.unlocks.add("shelter")
    x, z = _home(w)
    w.add_object("shelter-1", "shelter", x - 1.2, z + 0.6, math.atan2(-x, -z))


WISHES: dict[str, Wish] = {
    wish.id: wish
    for wish in [
        Wish("new_paints", "new paint colors", _wants_paints, _grant_paints),
        Wish(
            "party_hat",
            "a party hat",
            _wants_item("party_hat", _party_why),
            _grant_item("party_hat"),
        ),
        Wish(
            "round_glasses",
            "glasses",
            _wants_item("round_glasses", _glasses_why),
            _grant_item("round_glasses"),
        ),
        Wish("scarf", "a scarf", _wants_item("scarf", _scarf_why), _grant_item("scarf")),
        Wish("bench", "a bench at his favorite spot", _wants_bench, _grant_bench),
        Wish("shelter", "a little rain shelter", _wants_shelter, _grant_shelter),
    ]
}


@dataclass(slots=True)
class Request:
    id: str
    wish: str
    thing: str
    text: str  # what he said
    status: Literal["open", "approved", "declined"] = "open"
    asked_day: int = 0
    asked_at: float = 0.0  # game hours
    decided_day: int | None = None
    decided_at: float | None = None
    reply: str | None = None  # your note to him
    phrased: bool = False  # has his brain put it in his own words yet
    template: str | None = None  # the plain-words version, kept for reference

    def to_wire(self) -> dict[str, Any]:
        d = asdict(self)
        return {
            "id": d["id"],
            "wish": d["wish"],
            "thing": d["thing"],
            "text": d["text"],
            "status": d["status"],
            "askedDay": d["asked_day"],
            "decidedDay": d["decided_day"],
            "reply": d["reply"],
        }


def maybe_ask(world: World) -> Request | None:
    """If he wants something and it's been a while since he last asked, he asks."""
    now = world.game_hours
    if any(r.status == "open" for r in world.requests):
        return None
    last = max((r.decided_at or r.asked_at for r in world.requests), default=-1e9)
    if now - last < ASK_COOLDOWN_HOURS:
        return None
    for wish in WISHES.values():
        past = [r for r in world.requests if r.wish == wish.id]
        if any(r.status == "approved" for r in past):
            continue
        declined = [r.decided_at or 0 for r in past if r.status == "declined"]
        if declined and now - max(declined) < REASK_AFTER_DECLINE_HOURS:
            continue
        reason = wish.wants(world)
        if reason:
            world.request_counter += 1
            return Request(
                id=f"request-{world.request_counter}",
                wish=wish.id,
                thing=wish.thing,
                text=reason,
                asked_day=world.day,
                asked_at=now,
            )
    return None
