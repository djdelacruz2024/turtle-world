"""Build the decision eval's cases from simulated lives. Free: no API calls.

Each case is a real moment when his instincts were about to choose what to do next, captured
from a simulated life and saved whole (world state + his recent memories), so the eval can
rebuild exactly the decision the brain would see. Cases are tagged by situation and sampled
evenly across situations. Rare situations are made by adjusting a real moment; those cases
carry the tag "adjusted".

    python evals/decisions/build_cases.py          # writes cases.jsonl and cases.md
"""

import json
import random
import sys
import zlib
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from app.brain import prompts  # noqa: E402
from app.inner import activities as act  # noqa: E402
from app.inner.companions import FRIEND, is_active  # noqa: E402
from app.sim.objects import WorldObject, generate_starter_world  # noqa: E402
from app.sim.weather import is_night  # noqa: E402
from app.sim.world import World  # noqa: E402
from app.store import Store  # noqa: E402

SEEDS = range(1, 9)
DAYS = 14  # long enough for real friendships, loneliness, and boredom to happen
PER_TAG = 5
MIN_GAP_HOURS = 3.0  # don't take near-duplicate moments from the same life
SKIP_FIRST_HOURS = 6.0  # his first moments have no memories yet: not representative
EVENTS_KEPT = 150  # recent events saved per case (memory recall reads from these)

# Situation tags, in priority order: a moment gets the first that applies as its main tag.
TAGS = [
    "exhausted_night",
    "storm",
    "sad",
    "lonely",
    "bored",
    "friend_nearby",
    "happy",
    "ordinary",
]


def situation_tags(w: World) -> list[str]:
    e, n = w.inner.emotions, w.inner.needs
    tags = []
    if n.energy < 0.3 and is_night(w.time_of_day):
        tags.append("exhausted_night")
    if w.overcast > 0.8 and e.nervousness > 0.2:
        tags.append("storm")
    if e.sadness > 0.35:
        tags.append("sad")
    if e.loneliness > 0.5:
        tags.append("lonely")
    if e.boredom > 0.5:
        tags.append("bored")
    near = [
        c
        for c in w.companions.values()
        if c.state != "hidden"
        and c.trust >= FRIEND
        and abs(c.x - w.body.x) + abs(c.z - w.body.z) < 9
    ]
    if near:
        tags.append("friend_nearby")
    if e.joy > 0.55 and n.energy > 0.4 and n.social > 0.3:
        tags.append("happy")
    return tags or ["ordinary"]


def capture(w: World, events: list[dict], seed: int) -> dict:
    return {
        "seed": seed,
        "day": w.day,
        "time_of_day": round(w.time_of_day, 2),
        "world": w.to_dict(),
        "objects": [asdict(o) for o in w.objects.values()],
        "events": events[:EVENTS_KEPT],
        "tags": situation_tags(w),
    }


def restore(c: dict, rng_seed: int) -> World:
    objects = [WorldObject(**o) for o in c["objects"]]
    return World.from_dict(c["world"], objects, rng=random.Random(rng_seed))


def live_and_capture(seed: int, tmp: Path) -> list[dict]:
    store = Store(tmp / f"life-{seed}.db")
    w = World(generate_starter_world(), rng=random.Random(seed))
    moments: list[dict] = []
    last = -1e9

    def gate(world: World) -> bool:
        nonlocal last
        if world.game_hours >= SKIP_FIRST_HOURS and world.game_hours - last >= MIN_GAP_HOURS:
            store.append_events(world.drain_events())
            moments.append(capture(world, store.recent_events(EVENTS_KEPT), seed))
            last = world.game_hours
        return False  # never actually think: instincts carry on, so the life is unchanged

    w.brain_gate = gate
    for i in range(int(DAYS * 24 * 60 / 0.25)):
        w.tick(0.25)
        if i % 400 == 0:
            store.append_events(w.drain_events())
    store.close()
    return moments


def adjust(c: dict, tag: str) -> dict:
    """Turn a real ordinary moment into a rarer situation, keeping everything else real."""
    c = json.loads(json.dumps(c))
    world, inner = c["world"], c["world"]["inner"]
    if tag == "exhausted_night":
        world["time_of_day"] = 23.4
        inner["needs"]["energy"] = 0.15
    elif tag == "storm":
        world["weather"], world["overcast"] = "rain", 0.92
        inner["emotions"]["nervousness"] = 0.45
    elif tag == "sad":
        inner["emotions"]["sadness"] = 0.6
        inner["emotions"]["joy"] = 0.15
    elif tag == "lonely":
        inner["needs"]["social"] = 0.05
        inner["emotions"]["loneliness"] = 0.7
    elif tag == "bored":
        inner["needs"]["novelty"] = 0.05
        inner["emotions"]["boredom"] = 0.8
    elif tag == "friend_nearby":
        # A neighbor who's out right now becomes a real friend and sits a few steps away.
        body = world["body"]
        friend = next(c for c in world["companions"] if c["species"] == "frog")
        friend.update(
            trust=0.55, peak_trust=0.55, state="idle", x=body["x"] + 2.5, z=body["z"] + 1.5
        )
        friend["home_x"], friend["home_z"] = friend["x"], friend["z"]
    # Creatures keep their own schedules: anyone not out at the (possibly new) hour is asleep.
    for comp in world["companions"]:
        if not is_active(comp["species"], world["time_of_day"]):
            comp["state"] = "hidden"
    c["time_of_day"] = world["time_of_day"]
    c["tags"] = [tag, "adjusted"]
    return c


def main() -> None:
    import tempfile

    rng = random.Random(2026)
    pool: dict[str, list[dict]] = {t: [] for t in TAGS}
    with tempfile.TemporaryDirectory() as tmp:
        for seed in SEEDS:
            for m in live_and_capture(seed, Path(tmp)):
                pool[m["tags"][0]].append(m)

    cases: list[dict] = []
    ordinary = list(pool["ordinary"])
    rng.shuffle(ordinary)
    for tag in TAGS:
        found = pool[tag]
        rng.shuffle(found)
        # Spread across lives: prefer one moment per seed before taking seconds.
        by_seed: dict[int, list[dict]] = {}
        for m in found:
            by_seed.setdefault(m["seed"], []).append(m)
        picked: list[dict] = []
        while len(picked) < PER_TAG and any(by_seed.values()):
            for s in sorted(by_seed):
                if by_seed[s] and len(picked) < PER_TAG:
                    picked.append(by_seed[s].pop())
        while len(picked) < PER_TAG and tag != "ordinary" and ordinary:
            picked.append(adjust(ordinary.pop(), tag))
        cases += picked

    out = []
    for i, c in enumerate(cases, 1):
        c["id"] = f"d{i:02d}"
        out.append(c)
    (HERE / "cases.jsonl").write_text("\n".join(json.dumps(c) for c in out) + "\n")
    write_review(out)
    counts = {t: sum(c["tags"][0] == t for c in out) for t in TAGS}
    adjusted = sum("adjusted" in c["tags"] for c in out)
    print(f"{len(out)} cases: {counts} ({adjusted} adjusted)")


def write_review(cases: list[dict]) -> None:
    """cases.md: every case as the brain would see it, for the owner to review."""
    lines = [
        "# Decision eval: cases for review",
        "",
        "Each case is a moment from a simulated life when he was about to choose what to do.",
        "Below is exactly what the brain would be sent (the situation part; the system prompt is",
        "the same for all cases). `adjusted` means a real moment was changed to make a rare",
        "situation. Please check that these look like the moments that matter.",
        "",
        "| id | situation | other tags | life | day/time | instincts' top pick |",
        "|---|---|---|---|---|---|",
    ]
    bodies = []
    for c in cases:
        w = restore(c, rng_seed=zlib.crc32(c["id"].encode()))
        shortlist = act.shortlist(w)
        _, user, options = prompts.decision_request(w, shortlist, c["events"])
        top = options[0].text if options else "-"
        h, m = int(c["time_of_day"]), int((c["time_of_day"] % 1) * 60)
        lines.append(
            f"| {c['id']} | {c['tags'][0]} | {', '.join(c['tags'][1:]) or '-'} | {c['seed']} "
            f"| day {c['day']} {h:02d}:{m:02d} | {top} |"
        )
        bodies += ["", f"## {c['id']} ({', '.join(c['tags'])})", "", "````text", user, "````"]
    (HERE / "cases.md").write_text("\n".join(lines + bodies) + "\n")


if __name__ == "__main__":
    main()
