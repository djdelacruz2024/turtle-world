"""Simulate the turtle's life and print a wellbeing report.

python scripts/simulate.py                       # 14 days, seed 1
python scripts/simulate.py --days 30 --seed 7
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.inner.simulate import live  # noqa: E402


def bar(v: float, width: int = 20) -> str:
    """-1..1 mood as a bar centered on zero."""
    half = width // 2
    n = round(abs(v) * half)
    return (
        (" " * (half - n) + "#" * n + "|" + " " * half)
        if v < 0
        else (" " * half + "|" + "#" * n + " " * (half - n))
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    t0 = time.perf_counter()
    r = live(a.days, a.seed)
    p = r.personality
    print(f"\nTurtle seed {a.seed}, {a.days} days, owner visits/day: {a.visits}")
    print(
        f"personality: openness {p['openness']}  sociability {p['sociability']}  "
        f"routine {p['routine_love']}  bravery {p['bravery']}"
    )
    print(f"(simulated in {time.perf_counter() - t0:.1f}s)\n")

    print("day  mood (-1 .. +1)")
    for d, m in enumerate(r.daily_mood(), 1):
        print(f"{d:>3}  {bar(m)}  {m:+.2f}")

    print(f"\nmean mood          {r.mean_mood:+.2f}")
    print(f"time sad (>0.5)    {r.fraction(r.hourly_sadness, 0.5):.0%}")
    print(f"time bored (>0.6)  {r.fraction(r.hourly_boredom, 0.6):.0%}")
    print(f"time lonely (>0.5) {r.fraction(r.hourly_loneliness, 0.5):.0%}")

    print("\nhow he spent his waking time")
    for k, share in r.awake_share().items():
        print(f"  {k:<14} {share:>5.0%}")
    print(f"  (slept {r.activities['sleep']} times)")

    print("\nskills:", ", ".join(f"{h} {lvl}" for h, lvl in r.skills.items()) or "none")
    print("favorite places:", ", ".join(f"{k} ({v:.2f})" for k, v in r.favorites) or "none")
    print("learned tastes:", r.tastes)
    print("friends:", ", ".join(f"{k} {lvl} ({t})" for k, (lvl, t) in r.friends.items()))
    print("milestones:", {k: f"day {v['day']}" for k, v in r.milestones.items()})
    interesting = ("saw_shooting_star", "found_seed", "skill_up", "gave_up", "weather_changed")
    print("notable:", {k: r.events[k] for k in interesting if r.events[k]})


if __name__ == "__main__":
    main()
