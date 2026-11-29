"""Run his life headless at full speed and measure how he's doing.

This is how we check the emotion design before he lives it for real: does his mood stay
healthy, does he spread his time across many things, does anything spiral? No API calls, so
weeks of life take seconds.

    python scripts/simulate.py --days 14 --seed 3
"""

import random
from collections import Counter
from dataclasses import dataclass, field
from statistics import mean

from ..sim.objects import generate_starter_world
from ..sim.world import REAL_TIME_SCALE, World

DT = 0.25  # real seconds per tick


@dataclass
class LifeReport:
    days: int
    seed: int
    personality: dict
    hourly_mood: list[float] = field(default_factory=list)
    hourly_sadness: list[float] = field(default_factory=list)
    hourly_boredom: list[float] = field(default_factory=list)
    hourly_loneliness: list[float] = field(default_factory=list)
    activities: Counter = field(default_factory=Counter)
    hours_doing: Counter = field(default_factory=Counter)  # game hours per activity
    events: Counter = field(default_factory=Counter)
    skills: dict[str, int] = field(default_factory=dict)
    favorites: list = field(default_factory=list)
    tastes: dict[str, float] = field(default_factory=dict)

    @property
    def mean_mood(self) -> float:
        return mean(self.hourly_mood)

    def daily_mood(self) -> list[float]:
        return [mean(self.hourly_mood[d * 24 : (d + 1) * 24]) for d in range(self.days)]

    def fraction(self, series: list[float], above: float) -> float:
        return sum(v > above for v in series) / len(series)

    def awake_share(self) -> dict[str, float]:
        """Share of waking activity time (not counts: an hour of stargazing outweighs a sniff)."""
        awake = {k: v for k, v in self.hours_doing.items() if k != "sleep"}
        total = sum(awake.values()) or 1
        return {k: v / total for k, v in sorted(awake.items(), key=lambda kv: -kv[1])}


def live(days: int, seed: int, owner_visits_per_day: int = 0) -> LifeReport:
    """Simulate `days` game days. Optionally, the owner says hello a few times a day."""
    rng = random.Random(seed)
    world = World(generate_starter_world(), rng=rng)
    world.time_scale = REAL_TIME_SCALE
    report = LifeReport(days, seed, world.inner.personality.to_dict())

    ticks_per_hour = int(1 / (DT * REAL_TIME_SCALE))
    gap = 12 // max(1, owner_visits_per_day)
    visit_hours = {9 + i * gap for i in range(owner_visits_per_day)}
    for hour in range(days * 24):
        # A visit: you open the world for an hour and say hello.
        world.owner_watching = hour % 24 in visit_hours
        if world.owner_watching:
            world._owner_attention()
        for _ in range(ticks_per_hour):
            world.tick(DT)
            if world.run and world.run.phase == "doing":
                report.hours_doing[world.run.plan.kind] += DT * REAL_TIME_SCALE
            for ev in world.drain_events():
                report.events[ev.kind] += 1
                if ev.kind == "experienced":
                    report.activities[ev.data["activity"]] += 1
                elif ev.kind == "fell_asleep":
                    report.activities["sleep"] += 1
        e = world.inner.emotions
        report.hourly_mood.append(world.inner.mood)
        report.hourly_sadness.append(e.sadness)
        report.hourly_boredom.append(e.boredom)
        report.hourly_loneliness.append(e.loneliness)

    inner = world.inner
    report.skills = {h: inner.skill_level(h) for h in inner.skills}
    report.favorites = inner.places.favorites(world.game_hours)
    report.tastes = {k: round(v, 2) for k, v in inner.tastes.items()}
    return report
