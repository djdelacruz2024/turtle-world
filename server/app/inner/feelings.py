"""Emotions, needs, personality, and mood.

Three layers, fast to slow:
  emotions     spike on events and fade back toward a baseline (minutes to hours)
  mood         a running average of how the emotions feel overall (hours to days)
  personality  sets the baselines and what he's drawn to (fixed for now; reflection in M3b)

Needs (energy, social, novelty, comfort) drain over time. Low needs push emotions:
low novelty is boredom, low social is loneliness. Boredom is restless, not sad.
"""

import random
from dataclasses import asdict, dataclass, field, fields
from typing import Any

from ..sim.mathutil import clamp, smoothstep

# How long each emotion takes to fade back toward baseline (game hours, time constant).
TAU_HOURS: dict[str, float] = {
    "joy": 1.5,
    "sadness": 5.0,
    "curiosity": 1.0,
    "pride": 3.0,
    "frustration": 1.0,
    "calm": 3.0,
    "nervousness": 0.75,
}
MOOD_TAU_HOURS = 6.0

# Per game hour while awake. Sleep restores energy instead.
NEED_DRAIN: dict[str, float] = {"energy": 1 / 22, "social": 0.025, "novelty": 0.1, "comfort": 0.03}
SLEEP_RESTORE = 1 / 7  # a full night's sleep refills energy


@dataclass(slots=True)
class Emotions:
    joy: float = 0.3
    sadness: float = 0.0
    curiosity: float = 0.3
    boredom: float = 0.0  # derived from the novelty need
    loneliness: float = 0.0  # derived from the social need
    pride: float = 0.0
    frustration: float = 0.0
    calm: float = 0.3
    nervousness: float = 0.0

    def add(self, **deltas: float) -> None:
        for k, d in deltas.items():
            setattr(self, k, clamp(getattr(self, k) + d, 0.0, 1.0))

    def as_dict(self) -> dict[str, float]:
        return {f.name: round(getattr(self, f.name), 3) for f in fields(self)}


@dataclass(slots=True)
class Needs:
    """1.0 = fully satisfied, 0.0 = desperate."""

    energy: float = 1.0
    social: float = 0.8
    novelty: float = 0.8
    comfort: float = 0.7

    def add(self, **deltas: float) -> None:
        for k, d in deltas.items():
            setattr(self, k, clamp(getattr(self, k) + d, 0.0, 1.0))

    def as_dict(self) -> dict[str, float]:
        return {f.name: round(getattr(self, f.name), 3) for f in fields(self)}


# Activities and the starting taste he has for each (1.0 = neutral). Learned over time.
DEFAULT_TASTES: dict[str, float] = {
    "visit_flower": 1.1,
    "visit_tree": 0.9,
    "visit_rock": 0.8,
    "visit_bush": 0.9,
    "explore": 1.0,
    "swim": 1.0,
    "stargaze": 1.0,
    "cloud_watch": 0.9,
    "rest": 1.0,
    "shelter": 0.9,
    "rain_dance": 0.8,
    "see_surprise": 1.2,
    "dress_up": 0.9,
    "paint": 1.0,
    "visit_friend": 1.0,
}


@dataclass(slots=True)
class Personality:
    openness: float = 0.7  # seeks new things vs. sticks to the familiar when low
    sociability: float = 0.6  # how much he needs company
    routine_love: float = 0.5  # how much comfort he draws from the familiar
    bravery: float = 0.4  # how much storms rattle him
    tastes: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_TASTES))

    @classmethod
    def born(cls, rng: random.Random) -> "Personality":
        """Every new turtle is a little different."""
        return cls(
            openness=round(rng.uniform(0.45, 0.9), 2),
            sociability=round(rng.uniform(0.35, 0.85), 2),
            routine_love=round(rng.uniform(0.3, 0.75), 2),
            bravery=round(rng.uniform(0.2, 0.75), 2),
            tastes={k: round(v * rng.uniform(0.8, 1.25), 2) for k, v in DEFAULT_TASTES.items()},
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def boredom_level(needs: Needs) -> float:
    return smoothstep(0.45, 0.05, needs.novelty)


def loneliness_level(needs: Needs, p: Personality) -> float:
    return smoothstep(0.4, 0.05, needs.social) * (0.4 + 0.6 * p.sociability)


def baselines(p: Personality, e: Emotions, needs: Needs) -> dict[str, float]:
    """Where each emotion settles when nothing is happening."""
    return {
        "joy": 0.2,
        "calm": 0.2 + 0.25 * needs.comfort,
        "curiosity": 0.1 + 0.25 * p.openness + 0.25 * e.boredom * p.openness,
        "sadness": 0.3 * e.loneliness,  # missing company is the slow, real source of sadness
        "pride": 0.0,
        "frustration": 0.0,
        "nervousness": 0.0,
    }


def valence(e: Emotions) -> float:
    """How good this moment feels overall, -1..1."""
    v = (
        e.joy
        + 0.5 * e.calm
        + 0.6 * e.pride
        + 0.3 * e.curiosity
        - e.sadness
        - 0.4 * e.boredom
        - 0.5 * e.loneliness
        - 0.6 * e.frustration
        - 0.6 * e.nervousness
    )
    return clamp(v, -1.0, 1.0)


def mood_label(mood: float, e: Emotions) -> str:
    strongest = max(
        ("joy", "sadness", "curiosity", "boredom", "loneliness", "pride", "frustration"),
        key=lambda k: getattr(e, k),
    )
    if getattr(e, strongest) >= 0.5:
        return {
            "joy": "happy",
            "sadness": "sad",
            "curiosity": "curious",
            "boredom": "bored",
            "loneliness": "lonely",
            "pride": "proud",
            "frustration": "frustrated",
        }[strongest]
    if mood > 0.45:
        return "cheerful"
    if mood > 0.15:
        return "content"
    if mood > -0.15:
        return "so-so"
    return "down"


def expression_for(e: Emotions) -> str | None:
    """The face that matches his strongest feeling, or None for the default."""
    candidates = [
        ("happy", e.joy, 0.55),
        ("proud", e.pride, 0.45),
        ("sad", e.sadness, 0.4),
        ("frustrated", e.frustration, 0.4),
        ("surprised", e.nervousness, 0.45),
        ("curious", e.curiosity, 0.6),
        ("bored", e.boredom, 0.55),
    ]
    best = max(candidates, key=lambda c: c[1] - c[2])
    return best[0] if best[1] >= best[2] else None
