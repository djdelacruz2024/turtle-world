"""InnerLife: everything he feels, needs, likes, and is getting good at."""

import math
import random
from typing import Any

from ..sim.mathutil import clamp
from .familiarity import Familiarity
from .feelings import (
    MOOD_TAU_HOURS,
    NEED_DRAIN,
    SLEEP_RESTORE,
    TAU_HOURS,
    Emotions,
    Needs,
    Personality,
    baselines,
    boredom_level,
    loneliness_level,
    valence,
)
from .places import Places

TASTE_RANGE = (0.3, 2.0)
# Social need restored per game hour while you have the world open.
WATCHED_SOCIAL = 0.12
TASTE_LEARNING_RATE = 0.12
TASTE_RECALL = 0.02  # each experience pulls taste slightly back toward his nature


def level_for(xp_hours: float) -> int:
    """Skill level from hours of practice: 0.5h -> 1, 2h -> 2, 4.5h -> 3, 8h -> 4 ..."""
    return int(math.sqrt(max(0.0, xp_hours) / 0.5))


class InnerLife:
    def __init__(self, personality: Personality) -> None:
        self.personality = personality
        self.emotions = Emotions()
        self.needs = Needs()
        self.mood = 0.2
        self.familiarity = Familiarity()
        self.places = Places()
        # Learned taste for each activity, starting from his personality's priors.
        self.tastes: dict[str, float] = dict(personality.tastes)
        self.skills: dict[str, float] = {}  # hobby -> hours of practice
        self.sleeping = False

    @classmethod
    def born(cls, rng: random.Random) -> "InnerLife":
        return cls(Personality.born(rng))

    # ------------------------------------------------------------------ time passing

    def update(
        self,
        hours: float,
        *,
        now: float,
        place_key: str,
        storm: bool,
        sheltered: bool,
        watched: bool = False,
    ) -> None:
        if hours <= 0:
            return
        n, e, p = self.needs, self.emotions, self.personality

        if self.sleeping:
            n.add(energy=SLEEP_RESTORE * hours, novelty=-NEED_DRAIN["novelty"] * 0.3 * hours)
        else:
            n.add(energy=-NEED_DRAIN["energy"] * hours, novelty=-NEED_DRAIN["novelty"] * hours)
        n.add(social=-NEED_DRAIN["social"] * hours, comfort=-NEED_DRAIN["comfort"] * hours)
        if watched and not self.sleeping:
            n.add(social=WATCHED_SOCIAL * hours)  # he knows you're there

        # Favorite places comfort him just by being there; time spent somewhere makes it familiar.
        n.add(comfort=0.15 * min(1.0, self.places.attachment(place_key, now)) * hours)
        self.familiarity.bump(place_key, now, 0.5 * hours)

        e.boredom = 0.0 if self.sleeping else boredom_level(n)
        e.loneliness = loneliness_level(n, p)

        base = baselines(p, e, n)
        if storm and not sheltered:
            base["nervousness"] = 0.45 * (1 - p.bravery)
        # Sleep settles feelings faster. Things look better in the morning.
        speed = 3.0 if self.sleeping else 1.0
        for k, tau in TAU_HOURS.items():
            cur, target = getattr(e, k), base[k]
            setattr(e, k, target + (cur - target) * math.exp(-hours * speed / tau))

        self.mood += (valence(e) - self.mood) * (1 - math.exp(-hours / MOOD_TAU_HOURS))

    # ------------------------------------------------------------------ learning

    def novelty(self, kind: str, key: str, now: float) -> float:
        """How fresh this would feel. Mostly the activity itself: the 43rd flower of the week
        is still "smelling flowers again", even if that particular flower is new."""
        f = self.familiarity
        nov = 0.7 * f.novelty(kind, now) + 0.3 * f.novelty(key, now)
        # Skill keeps a hobby rewarding even when it's no longer new.
        return max(nov, min(0.5, 0.06 * self.skill_level_for(kind)))

    def learn_taste(self, kind: str, expected: float, actual: float) -> float:
        """Better than expected -> likes it more. Returns the prediction error."""
        error = actual - expected
        rel = clamp(error / max(expected, 0.05), -1.0, 1.0)
        prior = self.personality.tastes.get(kind, 1.0)
        t = self.tastes.get(kind, prior) * (1 + TASTE_LEARNING_RATE * rel)
        t += (prior - t) * TASTE_RECALL
        self.tastes[kind] = clamp(t, *TASTE_RANGE)
        return error

    def skill_level(self, hobby: str) -> int:
        return level_for(self.skills.get(hobby, 0.0))

    def skill_level_for(self, kind: str) -> int:
        hobby = HOBBY_FOR.get(kind)
        return self.skill_level(hobby) if hobby else 0

    def practice(self, hobby: str, hours: float) -> int | None:
        """Add practice time. Returns the new level if he just leveled up."""
        before = self.skill_level(hobby)
        self.skills[hobby] = self.skills.get(hobby, 0.0) + hours
        after = self.skill_level(hobby)
        return after if after > before else None

    # ------------------------------------------------------------------ persistence

    def to_dict(self, now: float) -> dict[str, Any]:
        return {
            "personality": self.personality.to_dict(),
            "emotions": self.emotions.as_dict(),
            "needs": self.needs.as_dict(),
            "mood": self.mood,
            "familiarity": self.familiarity.to_dict(now),
            "places": self.places.to_dict(now),
            "tastes": self.tastes,
            "skills": self.skills,
            "sleeping": self.sleeping,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], now: float) -> "InnerLife":
        life = cls(Personality(**data["personality"]))
        life.emotions = Emotions(**data["emotions"])
        life.needs = Needs(**data["needs"])
        life.mood = data["mood"]
        life.familiarity = Familiarity.from_dict(data["familiarity"], now)
        life.places = Places.from_dict(data["places"], now)
        life.tastes = data["tastes"]
        life.skills = data["skills"]
        life.sleeping = data["sleeping"]
        return life


# Activities that build a hobby skill.
HOBBY_FOR: dict[str, str] = {
    "visit_flower": "gardening",
    "explore": "exploring",
    "swim": "swimming",
    "stargaze": "stargazing",
    "cloud_watch": "cloud watching",
}
