"""His paintings.

At the easel he paints what's been on his mind, in colors that match how he feels. The subject
comes from his life: friends he trusts, places he loves, things that amazed him lately. The
palette comes from his emotions. Painting the same subject over and over gets old, so he moves
between subjects. Skill steadies his hand over time, but the style stays naive, like a
storybook drawn by a turtle.

Every painting is saved with how he felt while painting it, so we can study whether his art
reflects his inner life.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..sim.mathutil import clamp
from ..sim.weather import is_night

if TYPE_CHECKING:
    from ..sim.world import World

W, H = 240, 180

# Colors each feeling brings to the canvas.
FEELING_COLORS: dict[str, list[str]] = {
    "joy": ["#ffcf4a", "#ff9f43", "#ff7eb3"],
    "calm": ["#7ec8a9", "#8fb8e8", "#b8e0c8"],
    "sadness": ["#5b7db8", "#8a9bb5", "#4a5f8a"],
    "pride": ["#b28ee6", "#f2c94c", "#e67e9b"],
    "curiosity": ["#3fb6b2", "#f2a65a", "#9ad14b"],
    "boredom": ["#a8a29a", "#c2bba8", "#8f8a80"],
    "loneliness": ["#6c7ea8", "#9aa7c7", "#7a6fa0"],
    "nervousness": ["#c96a5a", "#8a6f9e", "#5f6f7a"],
    "frustration": ["#d9534f", "#a0522d", "#e07b39"],
}

SUBJECT_TITLE = {
    "pond": "The Pond",
    "flowers": "Flowers",
    "trees": "My Trees",
    "stars": "Stars",
    "sun": "Sunshine",
    "rain": "Rain",
    "frog": "My Friend the Frog",
    "bird": "Songbird",
    "rabbit": "The Shy Rabbit",
    "butterfly": "A Butterfly Visited",
    "fireflies": "Fireflies",
    "self": "Me",
}

MOOD_WORD = {
    "joy": "a happy day",
    "calm": "a quiet day",
    "sadness": "a blue day",
    "pride": "a proud day",
    "curiosity": "a curious day",
    "boredom": "a slow day",
    "loneliness": "a lonely day",
    "nervousness": "a stormy day",
    "frustration": "a hard day",
}


@dataclass(slots=True)
class Painting:
    id: str
    day: int
    time_of_day: float
    title: str
    subject: str
    spec: dict[str, Any]
    feelings: dict[str, Any]
    skill: int
    created_at: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)

    def to_wire(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "day": self.day,
            "timeOfDay": self.time_of_day,
            "title": self.title,
            "subject": self.subject,
            "spec": self.spec,
            "feelings": self.feelings,
            "skill": self.skill,
        }


def _subject_weights(world: World) -> dict[str, float]:
    """What's on his mind: weighted by what matters to him lately."""
    inner, now = world.inner, world.game_hours
    fam = inner.familiarity
    w: dict[str, float] = {"flowers": 0.6, "trees": 0.4, "sun": 0.3, "self": 0.15}
    w["pond"] = 0.3 + min(1.0, fam.value("swim", now) * 0.3)
    w["stars"] = 0.15 + 0.15 * inner.skill_level("stargazing") + fam.value("shooting_star", now)
    if world.weather == "rain":
        w["rain"] = 0.8
    for c in world.companions.values():
        w[c.species] = max(w.get(c.species, 0.0), 0.1 + 1.5 * c.trust)
    for kind in ("butterfly", "fireflies"):
        seen = fam.value(f"surprise:{kind}", now)
        if seen > 0.05:
            w[kind] = 0.3 + seen
    return w


def choose_subject(world: World) -> str:
    inner, now = world.inner, world.game_hours
    weights = _subject_weights(world)
    # Painting the same thing again is less inspiring.
    scored = {s: v * inner.familiarity.novelty(f"paint:{s}", now) for s, v in weights.items()}
    subjects = list(scored)
    return world.rng.choices(subjects, weights=[scored[s] for s in subjects], k=1)[0]


# The new paints you can give him (a request).
BRIGHT_PAINTS = ["#ff4fa3", "#22d3c5", "#ffe14d", "#9b5cff", "#ff8a1f"]


def _palette(world: World, rng: random.Random) -> tuple[list[str], str]:
    """Colors from his strongest feelings. Returns (palette, dominant feeling)."""
    e = world.inner.emotions.as_dict()
    ranked = sorted(FEELING_COLORS, key=lambda k: -e.get(k, 0))
    dominant = ranked[0] if e.get(ranked[0], 0) > 0.15 else "calm"
    colors: list[str] = []
    for k in ranked[:3]:
        n = max(1, round(3 * e.get(k, 0) / (e.get(ranked[0], 0) or 1)))
        colors += rng.sample(FEELING_COLORS[k], min(n, 3))
    if "bright_paints" in world.unlocks:
        colors += rng.sample(BRIGHT_PAINTS, 2)
    return colors or FEELING_COLORS["calm"], dominant


def compose(world: World, subject: str, skill: int, seed: int) -> dict[str, Any]:
    """A naive composition: sky, ground, the subject big in the middle, a few extras."""
    rng = random.Random(seed)
    palette, dominant = _palette(world, rng)
    night = subject in ("stars", "fireflies") or is_night(world.time_of_day)
    sad = dominant in ("sadness", "loneliness")
    sky = (
        ["#1c2a52", "#3d4f92"]
        if night
        else (["#8a9bb5", "#c7d3e3"] if sad or subject == "rain" else ["#8fd0ff", "#dff3ff"])
    )
    horizon = rng.uniform(0.55, 0.7) * H
    ground = "#3f6b3a" if night else rng.choice(["#7cc35b", "#8fcf5a", "#6fb35a"])

    els: list[dict[str, Any]] = []

    def add(kind: str, x: float, y: float, s: float, color: str | None = None) -> None:
        els.append(
            {
                "type": kind,
                "x": round(x, 1),
                "y": round(y, 1),
                "s": round(s, 1),
                "color": color or rng.choice(palette),
            }
        )

    # The sky
    if night:
        for _ in range(rng.randint(6, 14)):
            add(
                "star",
                rng.uniform(10, W - 10),
                rng.uniform(8, horizon - 20),
                rng.uniform(2, 5),
                "#fff6c2",
            )
        add("moon", rng.uniform(30, W - 30), rng.uniform(18, 45), 14, "#f4f1de")
    elif subject != "rain":
        add("sun", rng.uniform(25, W - 25), rng.uniform(18, 40), rng.uniform(14, 20), "#ffd34a")
    for _ in range(rng.randint(0, 2) if not night else 0):
        add("cloud", rng.uniform(20, W - 20), rng.uniform(15, 50), rng.uniform(12, 20), "#ffffff")

    # The subject, big and central-ish (children don't center things perfectly)
    cx, cy = W / 2 + rng.uniform(-30, 30), horizon + rng.uniform(-5, 18)
    big = 38 + skill * 2
    match subject:
        case "pond":
            add("pond", cx, horizon + 25, big * 1.4, "#4fb7e0")
            add("lily", cx - 15, horizon + 22, 8, "#4f9e45")
        case "flowers":
            for i in range(rng.randint(3, 6)):
                add(
                    "flower",
                    cx + (i - 2.5) * 22 + rng.uniform(-6, 6),
                    horizon + rng.uniform(5, 35),
                    rng.uniform(10, 16),
                )
        case "trees":
            for i in range(rng.randint(2, 3)):
                add(
                    "tree",
                    cx + (i - 1) * 55,
                    horizon + 4,
                    rng.uniform(30, 42),
                    rng.choice(["#4fa66a", "#5cb85c", "#7ac74f"]),
                )
        case "stars":
            for _ in range(10):
                add(
                    "star",
                    rng.uniform(15, W - 15),
                    rng.uniform(10, horizon - 10),
                    rng.uniform(4, 8),
                    "#fff6c2",
                )
        case "sun":
            add("sun", cx, horizon - 45, big, "#ffd34a")
        case "rain":
            for _ in range(rng.randint(14, 24)):
                add("raindrop", rng.uniform(5, W - 5), rng.uniform(5, horizon + 30), 4, "#5b8fd6")
        case "self":
            add("turtle", cx, cy, big, "#4f9e5a")
        case other:
            add(other, cx, cy, big * (0.8 if other == "bird" else 1.0))
    # And usually himself somewhere, small, as children do
    if subject != "self" and rng.random() < 0.45:
        add("turtle", rng.choice([35, W - 35]), horizon + 20, 18, "#4f9e5a")
    for _ in range(rng.randint(1, 4)):
        add("flower", rng.uniform(10, W - 10), rng.uniform(horizon + 15, H - 8), rng.uniform(5, 9))

    return {
        "w": W,
        "h": H,
        "sky": sky,
        "ground": ground,
        "horizon": round(horizon, 1),
        "elements": els,
        # Steadier hand with practice, but never perfectly steady.
        "wobble": round(clamp(1.0 - 0.1 * skill, 0.3, 1.0), 2),
        "seed": seed,
        "palette": palette,
        "dominant": dominant,
    }


def paint(world: World, subject: str) -> Painting:
    """He finishes a painting of `subject`. Returns it."""
    inner = world.inner
    skill = inner.skill_level("painting")
    seed = world.rng.randrange(1 << 30)
    spec = compose(world, subject, skill, seed)
    inner.familiarity.bump(f"paint:{subject}", world.game_hours)
    word = MOOD_WORD.get(spec["dominant"], "a day")
    world.painting_counter += 1
    return Painting(
        id=f"painting-{world.painting_counter}",
        day=world.day,
        time_of_day=round(world.time_of_day, 2),
        title=f"{SUBJECT_TITLE.get(subject, subject.title())}, on {word}",
        subject=subject,
        spec=spec,
        feelings={"emotions": inner.emotions.as_dict(), "mood": round(inner.mood, 3)},
        skill=skill,
    )
