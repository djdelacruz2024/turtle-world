"""What he can do, how he chooses, and what each experience does to him.

Choosing is a utility score per option, shaped by how he feels:
  - sad and open-minded   -> seeks joy (new, uncertain, could be great)
  - sad and routine-loving-> seeks comfort (favorite places, familiar things)
  - bored                 -> novelty counts for more
  - tired                 -> rest and sleep
  - nervous (storm)       -> shelter and comfort
then a softmax pick, so he isn't a robot that always takes the top option.

In M3b the LLM brain takes over choosing; this rule-based chooser stays as his autopilot
(and as the fallback when the API budget is spent).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..sim.mathutil import clamp
from ..sim.motion import Vec2
from ..sim.terrain import POND_RADIUS, POND_X, POND_Z, WATER_LEVEL, height_at
from ..sim.weather import is_night
from .companions import SPECIES, befriend
from .mind import HOBBY_FOR
from .places import cell_center, cell_key

if TYPE_CHECKING:
    from ..sim.world import World

SOFTMAX_TEMPERATURE = 0.1
DISTANCE_COST = 0.012


@dataclass(frozen=True, slots=True)
class ActivityDef:
    kind: str
    base_joy: float
    novelty_gain: float  # how much it refreshes the novelty need (scaled by how new it feels)
    comfort_gain: float
    social_gain: float
    energy_gain: float
    dwell: tuple[float, float]  # game hours spent doing it
    pose: str | None  # look_up | sit | sleep | swim
    emote: str | None
    line: str  # what the HUD says while he's doing it


# A table reads better than one field per line.
# fmt: off
CATALOG: dict[str, ActivityDef] = {
    d.kind: d
    for d in [
        #           kind            joy   novelty comfort social energy dwell(h)      pose       emote     HUD line
        ActivityDef("visit_flower", 0.35, 0.10,   0.05,   0,     0,     (0.05, 0.12), None,      "sniff",  "Smelling a flower"),
        ActivityDef("visit_tree",   0.25, 0.08,   0.06,   0,     0,     (0.05, 0.12), None,      "lookUp", "Looking up at a tree"),
        ActivityDef("visit_rock",   0.20, 0.08,   0.04,   0,     0,     (0.04, 0.10), None,      "nod",    "Inspecting a rock"),
        ActivityDef("visit_bush",   0.25, 0.08,   0.04,   0,     0,     (0.04, 0.10), None,      "hop",    "Bouncing by a bush"),
        ActivityDef("explore",      0.30, 0.35,   0.0,    0,     0,     (0.05, 0.15), None,      "lookUp", "Exploring somewhere new"),
        ActivityDef("swim",         0.40, 0.15,   0.05,   0,     0,     (0.3, 0.8),   "swim",    None,     "Paddling in the pond"),
        ActivityDef("stargaze",     0.50, 0.15,   0.10,   0,     0,     (0.5, 1.5),   "look_up", None,     "Stargazing"),
        ActivityDef("cloud_watch",  0.35, 0.10,   0.10,   0,     0.03,  (0.3, 1.0),   "look_up", None,     "Watching the clouds"),
        ActivityDef("rest",         0.10, 0.0,    0.30,   0,     0.08,  (0.3, 1.0),   "sit",     None,     "Resting at a favorite spot"),
        ActivityDef("sleep",        0.05, 0.0,    0.20,   0,     0,     (6.0, 9.0),   "sleep",   None,     "Sleeping"),
        ActivityDef("shelter",      0.10, 0.0,    0.35,   0,     0.03,  (0.5, 1.5),   "sit",     None,     "Sheltering under a tree"),
        ActivityDef("rain_dance",   0.40, 0.15,   0.0,    0,     0,     (0.1, 0.25),  None,      "hop",    "Dancing in the rain"),
        ActivityDef("see_surprise", 0.60, 0.30,   0.0,    0.06,  0,     (0.08, 0.2),  None,      "lookUp", "Watching something wonderful"),
        ActivityDef("dress_up",     0.30, 0.08,   0.08,   0,     0,     (0.05, 0.12), None,      "hop",    "Trying on clothes"),
        ActivityDef("paint",        0.34, 0.12,   0.10,   0,     0,     (0.3, 0.8),   "sit",     None,     "Painting at the easel"),
        ActivityDef("visit_friend", 0.30, 0.05,   0.10,   0,     0,     (0.25, 0.7),  "sit",     None,     "Spending time with a friend"),
    ]
}
# fmt: on

SURPRISE_LINES = {
    "butterfly": "Watching a butterfly",
    "fireflies": "Watching the fireflies",
    "seed": "Examining a strange seed",
}

OBJECT_ACTIVITY = {
    "flower": "visit_flower",
    "tree": "visit_tree",
    "pine": "visit_tree",
    "rock": "visit_rock",
    "bush": "visit_bush",
    "seed": "see_surprise",
    "dresser": "dress_up",
    "easel": "paint",
    "bench": "rest",
    "shelter": "shelter",
}


@dataclass(slots=True)
class Candidate:
    kind: str
    key: str
    target: Vec2 | None
    object_id: str | None = None
    surprise_id: str | None = None
    companion_id: str | None = None
    context: float = 1.0
    expected_joy: float = 0.0
    utility: float = 0.0
    reason: str = ""


# ---------------------------------------------------------------------- options


def candidates(world: World) -> list[Candidate]:
    rng, inner = world.rng, world.inner
    t, overcast = world.time_of_day, world.overcast
    night = is_night(t)
    raining = world.weather == "rain" and overcast > 0.6
    here = Vec2(world.body.x, world.body.z)
    home_key = inner.places.home(world.game_hours)
    home = Vec2(*cell_center(home_key)) if home_key else here
    out: list[Candidate] = []

    # Objects: a few random ones of each kind plus the nearest, so near and far both appear.
    by_kind: dict[str, list] = {}
    for o in world.objects.values():
        by_kind.setdefault(o.kind, []).append(o)
    for kind, objs in by_kind.items():
        activity = OBJECT_ACTIVITY.get(kind)
        if activity is None or activity == "see_surprise":
            continue
        if activity == "shelter" and not raining:
            continue
        objs_sorted = sorted(objs, key=lambda o: math.hypot(o.x - here.x, o.z - here.z))
        picks = {o.id: o for o in objs_sorted[:2]}
        for o in rng.sample(objs, min(3, len(objs))):
            picks[o.id] = o
        ctx = (0.5 if night else 1.0) * (0.8 if raining else 1.0)
        for o in picks.values():
            out.append(
                Candidate(activity, o.id, world.approach_point(o), object_id=o.id, context=ctx)
            )

    # Exploring: unfamiliar dry land.
    for _ in range(10):
        a, r = rng.uniform(0, math.tau), rng.uniform(4, 24)
        x, z = math.cos(a) * r, math.sin(a) * r
        if height_at(x, z) < WATER_LEVEL + 0.1 or math.hypot(x - here.x, z - here.z) < 5:
            continue
        ctx = (0.5 if night else 1.0) * (0.8 if raining else 1.0)
        out.append(Candidate("explore", cell_key(x, z), Vec2(x, z), context=ctx))

    a, r = rng.uniform(0, math.tau), rng.uniform(0, POND_RADIUS * 0.45)
    pond = Vec2(POND_X + math.cos(a) * r, POND_Z + math.sin(a) * r)
    out.append(Candidate("swim", "pond", pond, context=0.6 if night else 1.0))

    if night and overcast < 0.35:
        out.append(Candidate("stargaze", "sky:night", home, context=1 - overcast * 2))
    if not night and 0.12 < overcast < 0.65:
        ctx = clamp(1 - abs(overcast - 0.35) * 2, 0.2, 1.0)
        out.append(Candidate("cloud_watch", "sky:day", here, context=ctx))

    out.append(Candidate("rest", home_key or "rest", home))
    if inner.needs.energy < 0.35 or (night and inner.needs.energy < 0.8):
        out.append(Candidate("sleep", "sleep", home))

    if raining:
        trees = by_kind.get("tree", []) + by_kind.get("pine", [])
        if trees:
            nearest = min(trees, key=lambda o: math.hypot(o.x - here.x, o.z - here.z))
            out.append(Candidate("shelter", "shelter", world.approach_point(nearest)))
        out.append(Candidate("rain_dance", "rain", here))

    # Friends: he keeps a respectful distance that shrinks as trust grows.
    for comp in world.companions.values():
        if comp.state == "hidden":
            continue
        standoff = max(0.9, comp.comfort_distance(1.2) + 0.3)
        dx, dz = here.x - comp.x, here.z - comp.z
        d = math.hypot(dx, dz) or 1.0
        spot = Vec2(comp.x + dx / d * standoff, comp.z + dz / d * standoff)
        out.append(Candidate("visit_friend", comp.id, spot, companion_id=comp.id))

    for s in world.surprises:
        if s.kind == "shooting_star" or s.seen:
            continue
        target = Vec2(s.x, s.z)
        out.append(Candidate("see_surprise", f"surprise:{s.kind}", target, surprise_id=s.id))

    # His body overrides everything else: exhausted at night (or utterly drained any time), the
    # only options are sleep and rest. Neither his instincts nor his AI brain can talk him out of it.
    if is_exhausted(world):
        resting = [c for c in out if c.kind in ("sleep", "rest")]
        if resting:
            return resting
    return out


EXHAUSTED_AT_NIGHT = 0.25
EXHAUSTED_ANY_TIME = 0.1


def is_exhausted(world: World) -> bool:
    energy = world.inner.needs.energy
    night = is_night(world.time_of_day)
    return energy < EXHAUSTED_ANY_TIME or (night and energy < EXHAUSTED_AT_NIGHT)


# ---------------------------------------------------------------------- choosing


def expected_joy(world: World, c: Candidate) -> float:
    inner = world.inner
    d = CATALOG[c.kind]
    taste = inner.tastes.get(c.kind, 1.0)
    nov = inner.novelty(c.kind, c.key, world.game_hours)
    mastery = 1 + 0.08 * inner.skill_level_for(c.kind)
    joy = d.base_joy * taste * nov * c.context * mastery
    if c.companion_id and (comp := world.companions.get(c.companion_id)):
        joy *= 0.6 + 0.6 * comp.trust  # time with a friend means more as you get closer
    return joy


def company_value(world: World, c: Candidate) -> float:
    """How much an hour together fills his need for company. Does not wear out."""
    comp = world.companions.get(c.companion_id or "")
    if comp is None:
        return 0.0
    return 0.3 * (0.4 + 0.6 * comp.trust) * SPECIES[comp.species].affinity


def score(world: World, c: Candidate) -> Candidate:
    inner = world.inner
    e, n, p = inner.emotions, inner.needs, inner.personality
    d = CATALOG[c.kind]
    nov = inner.novelty(c.kind, c.key, world.game_hours)
    c.expected_joy = expected_joy(world, c)

    terms = {
        "joy": c.expected_joy * (1.0 + e.sadness * p.openness + 0.5 * e.boredom),
        "novelty": d.novelty_gain * nov * (1 - n.novelty) * (0.5 + p.openness),
        "comfort": d.comfort_gain
        * (1 - n.comfort)
        * (0.5 + p.routine_love + e.sadness * (1 - p.openness) + e.nervousness),
        "social": (d.social_gain + company_value(world, c) * 0.5)
        * (1 - n.social)
        * (1 + p.sociability),
        "energy": d.energy_gain * (1 - n.energy) * 1.5,
        "curiosity": 0.35 * e.curiosity if c.kind == "see_surprise" else 0.0,
        "tired": 0.0,
    }
    night = is_night(world.time_of_day)
    if c.kind == "sleep":
        # Evenings are for stargazing; the pull to bed builds late at night or when worn out.
        late = world.time_of_day >= 23 or world.time_of_day < 5
        terms["tired"] = (0.9 if late else 0.25 if night else 0.0) + max(0.0, 0.4 - n.energy) * 4
    elif c.kind == "rest" and n.energy < 0.4:
        terms["tired"] = 0.25
    elif n.energy < 0.2:
        terms["tired"] = -0.3  # too worn out for anything else

    if c.target is not None:
        dist = math.hypot(c.target.x - world.body.x, c.target.z - world.body.z)
    else:
        dist = 0.0
    c.utility = sum(terms.values()) - DISTANCE_COST * dist
    c.reason = _reason(terms, e, c)
    return c


def _reason(terms: dict[str, float], e, c: Candidate) -> str:
    top = max(terms, key=lambda k: terms[k])
    if top == "tired":
        return "tired"
    if top == "comfort":
        if e.nervousness > 0.3:
            return "nervous, wants somewhere safe"
        return "feeling down, wants comfort" if e.sadness > 0.3 else "wants to feel cozy"
    if top == "novelty":
        return "bored, wants something new" if e.boredom > 0.4 else "wants something new"
    if top == "curiosity":
        return "curious"
    if top == "social":
        return "wants company"
    if e.sadness > 0.3:
        return "feeling down, looking for joy"
    return "enjoys this"


def pick(world: World, options: list[Candidate]) -> Candidate | None:
    """His instincts' choice among scored options: usually the best, not always."""
    if not options:
        return None
    best = max(c.utility for c in options)
    weights = [math.exp((c.utility - best) / SOFTMAX_TEMPERATURE) for c in options]
    return world.rng.choices(options, weights=weights, k=1)[0]


def choose(world: World) -> Candidate | None:
    return pick(world, [score(world, c) for c in candidates(world)])


def shortlist(world: World, n: int = 6, per_kind: int = 1) -> list[Candidate]:
    """The best few options to think over, with at most `per_kind` of any one activity, so the
    brain gets a real choice rather than six flowers."""
    ranked = sorted((score(world, c) for c in candidates(world)), key=lambda c: -c.utility)
    out: list[Candidate] = []
    seen: dict[str, int] = {}
    for c in ranked:
        if seen.get(c.kind, 0) >= per_kind:
            continue
        seen[c.kind] = seen.get(c.kind, 0) + 1
        out.append(c)
        if len(out) == n:
            break
    return out


# ---------------------------------------------------------------------- experiencing


@dataclass(slots=True)
class Experience:
    joy: float
    expected: float
    importance: int


def experience(world: World, c: Candidate) -> Experience:
    """He arrives and does the thing. Feelings and needs change right away."""
    inner, now = world.inner, world.game_hours
    e, n, p = inner.emotions, inner.needs, inner.personality
    d = CATALOG[c.kind]
    nov = inner.novelty(c.kind, c.key, now)
    expected = c.expected_joy or expected_joy(world, c)
    # Some days a thing is better than others. Mean-1 noise, so tastes don't creep upward.
    actual = expected_joy(world, c) * world.rng.lognormvariate(-0.045, 0.3)

    before = e.as_dict()
    e.add(joy=actual * 0.9, calm=0.15 * d.comfort_gain)
    error = inner.learn_taste(c.kind, expected, actual)
    if error > 0.12:
        e.add(joy=0.1, curiosity=0.1)  # pleasant surprise
    elif error < -0.12:
        e.add(sadness=0.25 * -error)  # a little disappointed

    n.add(
        novelty=d.novelty_gain * nov,
        # Familiar things are grounding, more so for a turtle who loves routine.
        comfort=d.comfort_gain + 0.12 * (1 - nov) * p.routine_love,
        social=d.social_gain,
        energy=d.energy_gain,
    )
    if c.companion_id:
        n.add(social=company_value(world, c) * 0.15)  # hello again
    inner.familiarity.bump(c.kind, now)
    inner.familiarity.bump(c.key, now)
    # Good moments make a place meaningful.
    inner.places.add(cell_key(world.body.x, world.body.z), now, actual * 0.4)

    after = e.as_dict()
    intensity = sum(abs(after[k] - before[k]) for k in after)
    importance = int(clamp(round(1 + intensity * 12), 1, 10))
    return Experience(actual, expected, importance)


def finish(world: World, c: Candidate, hours_spent: float) -> int | None:
    """He's done. Practice counts toward skill; returns a new level if he leveled up."""
    if c.kind != "sleep":
        # Long sessions wear in more than quick ones: an hour in the pond isn't one dip.
        world.inner.familiarity.bump(c.kind, world.game_hours, hours_spent)
    if c.companion_id and (comp := world.companions.get(c.companion_id)):
        world.inner.needs.add(social=company_value(world, c) * hours_spent)
        reached = befriend(comp, hours_spent, world.inner.emotions.calm)
        if reached:
            world.inner.emotions.add(joy=0.3, pride=0.1)
            world.log_event(
                "friendship", companion=comp.id, species=comp.species, level=reached, importance=8
            )
            world.milestone(f"first {reached}", companion=comp.id, species=comp.species)
    hobby = HOBBY_FOR.get(c.kind)
    if hobby is None:
        return None
    level = world.inner.practice(hobby, hours_spent)
    if level:
        world.inner.emotions.add(pride=0.45, joy=0.15)
    return level
