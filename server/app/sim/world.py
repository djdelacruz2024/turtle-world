"""The authoritative world: clock, weather, the turtle's body and inner life, and the objects
around him.

Everything here is plain, synchronous, and deterministic given an RNG, so it is easy to test.
The runtime (app/runtime.py) ticks it on a timer, persists it, and streams it to browsers.
"""

import math
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from ..inner import activities as act
from ..inner import art, wardrobe, wishes
from ..inner.companions import SPECIES, Companion, spawn_companions, update_companion
from ..inner.feelings import expression_for, mood_label
from ..inner.mind import InnerLife
from ..inner.places import cell_center, cell_key
from ..inner.surprises import Surprise, spawn
from .mathutil import approach
from .motion import MoveIntent, TurtleBody, Vec2, step_body
from .objects import INTERACT_RADIUS, WorldObject, ensure_furniture
from .weather import OVERCAST, Weather, is_night, next_weather

Expression = Literal[
    "content", "happy", "curious", "sleepy", "surprised", "sad", "proud", "bored", "frustrated"
]
EmoteKind = Literal["hop", "sniff", "lookUp", "nod"]

EMOTE_DURATION: dict[str, float] = {"hop": 0.7, "sniff": 2.0, "lookUp": 2.2, "nod": 1.4}

# One game hour per real minute.
REAL_TIME_SCALE = 1 / 60
# Manual driving stops if the browser stops refreshing the input (e.g. tab closed mid-drive).
DRIVE_TIMEOUT = 0.5
DRIVEN = "Being driven by you"
# After you direct him somewhere, he lingers this long (real seconds) before deciding for himself.
OWNER_HOLD_SECONDS = 8.0
# If he can't reach where he was going in this long (real seconds), he gives up.
GIVE_UP_SECONDS = 45.0
# A surprise this close can pull him away from what he's doing.
NOTICE_DISTANCE = 14.0
# He only pauses this long (real seconds) for his brain before going on instinct.
BRAIN_TIMEOUT = 20.0
# Moments worth thinking about right away, rather than waiting for the next scheduled thought.
NOTABLE_EVENTS = {
    "woke",
    "friendship",
    "milestone",
    "request_granted",
    "request_declined",
    "skill_up",
    "saw_shooting_star",
    "found_seed",
    "crafted",
}


@dataclass(slots=True)
class Emote:
    kind: EmoteKind
    elapsed: float = 0.0
    duration: float = 1.0


@dataclass(slots=True)
class DriveInput:
    forward: float = 0.0
    turn: float = 0.0
    run: bool = False

    @property
    def active(self) -> bool:
        return self.forward != 0 or self.turn != 0


@dataclass(slots=True)
class WorldEvent:
    """Something notable that happened. Stored in SQLite; becomes the turtle's memory stream.

    `importance` (1-10) comes from how strongly he felt it. Vivid moments are what he'll
    remember when the memory system arrives in M3b.
    """

    kind: str
    day: int
    time_of_day: float
    data: dict[str, Any] = field(default_factory=dict)
    importance: int = 1


@dataclass(slots=True)
class Awaiting:
    """He's pausing to think over these options; his brain has been asked."""

    token: int
    options: list[act.Candidate]
    waited: float = 0.0


@dataclass(slots=True)
class Run:
    """An activity in progress."""

    plan: act.Candidate
    phase: Literal["going", "doing"] = "going"
    subject: str | None = None  # what he's painting
    going_seconds: float = 0.0
    started_at: float = 0.0  # game hours when "doing" began
    dwell: float = 0.0  # game hours to spend doing it
    by_owner: bool = False


class World:
    def __init__(
        self,
        objects: list[WorldObject],
        rng: random.Random | None = None,
        inner: InnerLife | None = None,
    ) -> None:
        self.rng = rng or random.Random()

        self.day = 1
        self.time_of_day = 8.0
        self.time_scale = REAL_TIME_SCALE
        self.game_hours = 0.0  # total game time lived; never wraps

        self.weather: Weather = "clear"
        self.auto_weather = True
        self.overcast = 0.0
        self.hours_until_weather_change = 3.0

        self.body = TurtleBody(heading=0.6)
        self.target: Vec2 | None = None
        self.activity = "Waking up in the meadow"
        self.pose: str | None = None

        self.inner = inner or InnerLife.born(self.rng)
        self.autonomous = True
        # His brain (M3b). The runtime sets brain_gate when an AI brain is available.
        self.brain_gate: Callable[[World], bool] | None = None
        self.awaiting: Awaiting | None = None
        self.awaiting_counter = 0
        self.notable = False  # something happened worth thinking about soon
        self.name: str | None = None  # he chooses it himself
        self.beliefs: list[str] = []  # what he believes about himself, from reflection
        self.thought: str | None = None  # his latest thought, in his own words
        self.thought_seq = 0
        self.last_reflection_wall = 0.0  # wall clock of his last reflection
        self.run: Run | None = None
        self.owner_hold = 0.0

        self.expression_override: Expression | None = None
        self.expression_timer = 0.0
        self.emote: Emote | None = None

        self.drive = DriveInput()
        self.drive_remaining = 0.0

        self.objects: dict[str, WorldObject] = {o.id: o for o in objects}
        self.objects_version = 1
        if ensure_furniture(self.objects):
            self.objects_version += 1
        self.wardrobe: list[str] = wardrobe.starting_wardrobe()
        self.outfit: dict[str, str | None] = {"hat": None, "face": None, "neck": None}
        self.painting_counter = 0
        self.latest_painting: str | None = None
        self.pending_paintings: list[art.Painting] = []
        self.counts: Counter[str] = Counter()  # how often he's done each thing
        self.unlocks: set[str] = set()  # things granted by requests
        self.requests: list[wishes.Request] = []
        self.request_counter = 0
        # One snapshot of his feelings per game hour, for research.
        self.last_sample_hour = -1
        self.pending_mood_samples: list[dict[str, Any]] = []
        self.companions: dict[str, Companion] = spawn_companions(self.rng, self._trees())
        self.milestones: dict[str, dict[str, Any]] = {}  # first friend, first painting, ...
        self.surprises: list[Surprise] = []
        self.surprise_counter = 0
        self.pending_events: list[WorldEvent] = []

    # ------------------------------------------------------------------ simulation

    def tick(self, dt: float) -> None:
        hours = dt * self.time_scale
        self.game_hours += hours
        self._advance_clock(hours)
        self._advance_weather(dt)
        self._update_surprises(hours)
        trees = self._trees()
        for comp in self.companions.values():
            update_companion(
                comp,
                dt=dt,
                hours=hours,
                t=self.time_of_day,
                rng=self.rng,
                turtle=(self.body.x, self.body.z),
                turtle_speed=abs(self.body.speed),
                trees=trees,
            )

        self._hourly()
        doing = self.run.plan.kind if self.run and self.run.phase == "doing" else None
        self.inner.update(
            hours,
            now=self.game_hours,
            place_key=cell_key(self.body.x, self.body.z),
            storm=self.overcast > 0.8,
            sheltered=doing in ("shelter", "sleep"),
        )

        if self.drive_remaining > 0:
            self.drive_remaining -= dt
            if self.drive_remaining <= 0:
                self.drive = DriveInput()
        manual = self.drive.active
        if manual and self.run:
            self._cancel_run()
        if manual:
            self.target = None
            self.awaiting = None
        if self.awaiting:
            self.awaiting.waited += dt
            if self.awaiting.waited > BRAIN_TIMEOUT:
                self.instinct_choice(self.awaiting.token)
        self.owner_hold = max(0.0, self.owner_hold - dt)

        if (
            self.autonomous
            and not manual
            and self.run is None
            and self.target is None
            and self.owner_hold <= 0
            and self.emote is None
            and self.awaiting is None
        ):
            self._decide()

        intent = MoveIntent(self.drive.forward, self.drive.turn, self.drive.run, self.target)
        self.body, arrived = step_body(self.body, intent, dt)

        if self.run:
            self._advance_run(dt, arrived)
        elif arrived:
            self.target = None
            self.activity = "Resting"
            self.owner_hold = OWNER_HOLD_SECONDS
            self.log_event("arrived", x=round(self.body.x, 2), z=round(self.body.z, 2))
        elif manual:
            self.activity = DRIVEN
        elif self.activity == DRIVEN and self.body.action == "idle":
            self.activity = "Resting"
            self.owner_hold = OWNER_HOLD_SECONDS

        if self.emote:
            self.emote.elapsed += dt
            if self.emote.elapsed >= self.emote.duration:
                self.emote = None
        if self.expression_override:
            self.expression_timer -= dt
            if self.expression_timer <= 0:
                self.expression_override = None

    def _advance_clock(self, hours: float) -> None:
        self.time_of_day += hours
        while self.time_of_day >= 24:
            self.time_of_day -= 24
            self.day += 1
            self.log_event("new_day", mood=round(self.inner.mood, 2))

    def _advance_weather(self, dt: float) -> None:
        if self.auto_weather:
            self.hours_until_weather_change -= dt * self.time_scale
            if self.hours_until_weather_change <= 0:
                new = next_weather(self.weather, self.rng.random())
                if new != self.weather:
                    self.log_event("weather_changed", before=self.weather, after=new)
                self.weather = new
                self.hours_until_weather_change = 2 + self.rng.random() * 3
        before = self.overcast
        self.overcast = approach(self.overcast, OVERCAST[self.weather], dt * 0.12)
        # A storm rolling in sends him looking for shelter.
        if (
            before <= 0.8 < self.overcast
            and self.run
            and self.run.plan.kind
            not in (
                "shelter",
                "sleep",
                "rain_dance",
            )
        ):
            self._cancel_run()

    # ------------------------------------------------------------------ inner life

    def _decide(self) -> None:
        if self.brain_gate is not None and self.brain_gate(self):
            options = act.shortlist(self)
            if options:
                self.awaiting_counter += 1
                self.awaiting = Awaiting(self.awaiting_counter, options)
                self.notable = False
                self.activity = "Thinking it over"
                return
        plan = act.choose(self)
        if plan is not None:
            self._start_run(plan)

    def accept_choice(self, token: int, index: int, thought: str) -> bool:
        """His brain chose. Returns False if the moment has passed (he moved on already)."""
        a = self.awaiting
        if a is None or a.token != token or not 0 <= index < len(a.options):
            return False
        self.awaiting = None
        plan = a.options[index]
        plan.reason = "thought it over"
        if thought:
            self.thought = thought
            self.thought_seq += 1
        self.log_event("decided", choice=plan.kind, target=plan.key, thought=thought, importance=3)
        self._start_run(plan)
        return True

    def instinct_choice(self, token: int) -> None:
        """No answer from his brain (timeout, budget, error): his instincts choose instead."""
        a = self.awaiting
        if a is None or a.token != token:
            return
        self.awaiting = None
        plan = act.pick(self, a.options)
        if plan is not None:
            self._start_run(plan)

    def reflect(self, summary: str, beliefs: list[str], name: str | None) -> None:
        """He looked back on his recent life."""
        if beliefs:
            self.beliefs = beliefs
        if name and not self.name:
            self.name = name
            self.milestone("chose his name", name=name)
        if summary:
            self.log_event("reflected", summary=summary, importance=6)

    def rephrase_request(self, request_id: str, text: str | None) -> None:
        req = next((r for r in self.requests if r.id == request_id), None)
        if req is None or req.status != "open":
            return
        if text:
            req.template, req.text = req.text, text
        req.phrased = True  # even if phrasing failed: don't keep retrying

    def _start_run(self, plan: act.Candidate, by_owner: bool = False) -> None:
        self.run = Run(plan, by_owner=by_owner)
        self.inner.sleeping = False
        d = act.CATALOG[plan.kind]
        self.activity = self._line(plan, d)
        if (
            plan.target is None
            or math.hypot(plan.target.x - self.body.x, plan.target.z - self.body.z) < 0.5
        ):
            self.target = None
            self._begin_doing()
        else:
            self.target = plan.target

    def _hourly(self) -> None:
        hour = int(self.game_hours)
        if hour <= self.last_sample_hour:
            return
        self.last_sample_hour = hour
        inner = self.inner
        self.pending_mood_samples.append(
            {
                "hour": hour,
                "day": self.day,
                "time_of_day": round(self.time_of_day, 2),
                "mood": round(inner.mood, 3),
                "emotions": inner.emotions.as_dict(),
                "needs": inner.needs.as_dict(),
                "doing": self.run.plan.kind if self.run else None,
                "weather": self.weather,
            }
        )
        req = wishes.maybe_ask(self)
        if req:
            self.requests.append(req)
            self.log_event("asked", request=req.id, thing=req.thing, text=req.text, importance=6)
            self.milestone("first request", request=req.id, thing=req.thing)

    def open_request(self) -> wishes.Request | None:
        return next((r for r in self.requests if r.status == "open"), None)

    def decide_request(self, request_id: str, approve: bool, message: str | None) -> str | None:
        """You answer him. Returns an error message, or None on success."""
        req = next((r for r in self.requests if r.id == request_id), None)
        if req is None:
            return f"no such request: {request_id}"
        if req.status != "open":
            return f"{request_id} was already {req.status}"
        req.status = "approved" if approve else "declined"
        req.decided_day, req.decided_at = self.day, self.game_hours
        req.reply = (message or "").strip() or None
        if approve:
            wishes.WISHES[req.wish].grant(self)
            self.inner.emotions.add(joy=0.2, curiosity=0.15)  # the new thing is here
            self.log_event("request_granted", request=req.id, thing=req.thing, importance=7)
            self.milestone("first wish granted", request=req.id, thing=req.thing)
        else:
            self.inner.emotions.add(sadness=0.08)  # a small disappointment; he'll get over it
            self.log_event("request_declined", request=req.id, thing=req.thing, importance=5)
        if req.reply:
            # Your note is a memory, not a mood boost. He isn't a pet.
            self.log_event("owner_message", request=req.id, text=req.reply, importance=6)
        return None

    def add_object(self, oid: str, kind: str, x: float, z: float, rotation: float) -> None:
        self.objects[oid] = WorldObject(oid, kind, x, z, rotation, 1.0, 0, created_by="owner")  # type: ignore[arg-type]
        self.objects_version += 1

    def _trees(self) -> list[tuple[float, float, float]]:
        return [(o.x, o.z, o.scale) for o in self.objects.values() if o.kind in ("tree", "pine")]

    def milestone(self, what: str, **data: Any) -> None:
        """Firsts in his life. Recorded once, remembered vividly."""
        if what in self.milestones:
            return
        self.milestones[what] = {"day": self.day, "time": round(self.time_of_day, 2), **data}
        self.log_event("milestone", what=what, importance=9, **data)

    def _line(self, plan: act.Candidate, d: act.ActivityDef) -> str:
        if plan.companion_id and (comp := self.companions.get(plan.companion_id)):
            return f"Spending time with {SPECIES[comp.species].label}"
        if plan.kind == "see_surprise" and plan.surprise_id:
            s = self._surprise(plan.surprise_id)
            if s:
                return act.SURPRISE_LINES.get(s.kind, d.line)
        return d.line

    def _advance_run(self, dt: float, arrived: bool) -> None:
        run = self.run
        assert run is not None
        if run.phase == "going":
            run.going_seconds += dt
            if arrived:
                self.target = None
                self._begin_doing()
            elif run.going_seconds > GIVE_UP_SECONDS:
                self.inner.emotions.add(frustration=0.25)
                self.log_event("gave_up", activity=run.plan.kind, importance=3)
                self._cancel_run()
            return

        spent = self.game_hours - run.started_at
        if run.plan.kind == "sleep":
            rested = self.inner.needs.energy >= 0.95 and not is_night(self.time_of_day)
            if rested or (spent > 3 and 9 <= self.time_of_day < 12):
                self._finish_run(spent)
        elif spent >= run.dwell:
            self._finish_run(spent)

    def _begin_doing(self) -> None:
        run = self.run
        assert run is not None
        plan = run.plan
        d = act.CATALOG[plan.kind]
        if (
            plan.kind == "see_surprise"
            and plan.surprise_id
            and not self._surprise(plan.surprise_id)
        ):
            self._cancel_run()  # it flew away before he got there
            return
        if plan.companion_id:
            comp = self.companions.get(plan.companion_id)
            if (
                comp is None
                or comp.state == "hidden"
                or math.hypot(comp.x - self.body.x, comp.z - self.body.z)
                > comp.comfort_distance(0) + 3
            ):
                self.inner.emotions.add(sadness=0.04)  # it slipped away before he got there
                self.log_event("friend_left", companion=plan.companion_id, importance=2)
                self._cancel_run()
                return
            self.body.heading = math.atan2(comp.x - self.body.x, comp.z - self.body.z)
        if plan.object_id and plan.object_id in self.objects:
            obj = self.objects[plan.object_id]
            self.body.heading = math.atan2(obj.x - self.body.x, obj.z - self.body.z)
        run.phase = "doing"
        run.started_at = self.game_hours
        # He lingers over things that still feel fresh and moves on sooner from the familiar.
        freshness = self.inner.novelty(plan.kind, plan.key, self.game_hours)
        run.dwell = self.rng.uniform(*d.dwell) * (
            1.0 if plan.kind == "sleep" else 0.35 + 0.65 * freshness
        )
        self.pose = d.pose
        if d.emote:
            self.play_emote(d.emote, force=True)  # type: ignore[arg-type]
        if plan.kind == "sleep":
            self.inner.sleeping = True
            self.log_event("fell_asleep", importance=1)
            return
        if plan.kind == "paint":
            # Decide what to paint first: an old subject feels less inspiring than a new one.
            run.subject = art.choose_subject(self)
            plan.key = f"paint:{run.subject}"
            self.activity = f"Painting {art.SUBJECT_TITLE.get(run.subject, run.subject).lower()}"

        exp = act.experience(self, plan)
        self.counts[plan.kind] += 1
        if (
            plan.object_id
            and self.objects.get(plan.object_id, None)
            and self.objects[plan.object_id].kind in ("bench", "shelter")
        ):
            self.inner.needs.add(comfort=0.12)  # a proper seat or roof is cozier than grass
        if plan.kind == "dress_up":
            outfit = wardrobe.choose_outfit(self)
            wardrobe.wear(self, outfit)
            wardrobe.learn_item_taste(self, outfit, exp.joy / max(exp.expected, 0.05) / 2)
            self.log_event("dressed", outfit=outfit, importance=2)
            if any(outfit.values()):
                self.milestone("first outfit", outfit=outfit)
        if (
            plan.kind == "visit_flower"
            and "flower_crown" not in self.wardrobe
            and self.inner.skill_level("gardening") >= 2
            and self.rng.random() < 0.2
        ):
            # A good gardener can weave his own flower crown.
            self.wardrobe.append("flower_crown")
            self.inner.emotions.add(pride=0.35, joy=0.2)
            self.log_event("crafted", item="flower_crown", importance=7)
            self.milestone("first thing he made", item="flower_crown")
        data: dict[str, Any] = {
            "activity": plan.kind,
            "target": plan.key,
            "joy": round(exp.joy, 3),
            "expected": round(exp.expected, 3),
            "reason": "you asked" if run.by_owner else plan.reason,
        }
        if plan.object_id:
            data["object_id"] = plan.object_id
        if plan.surprise_id:
            s = self._surprise(plan.surprise_id)
            if s:
                s.seen = True
                data["surprise"] = s.kind
                extra = {"butterfly": {"curiosity": 0.2}, "fireflies": {"calm": 0.2}}
                self.inner.emotions.add(**extra.get(s.kind, {"curiosity": 0.35}))
                if s.kind == "seed":
                    self.log_event("found_seed", object_id=s.id, importance=6)
        self.log_event("experienced", importance=exp.importance, **data)

    def _finish_run(self, spent: float) -> None:
        run = self.run
        assert run is not None
        if run.plan.kind == "sleep":
            self.inner.sleeping = False
            self.log_event("woke", energy=round(self.inner.needs.energy, 2), importance=1)
        if run.plan.kind == "paint" and run.subject:
            p = art.paint(self, run.subject)
            self.pending_paintings.append(p)
            self.latest_painting = p.id
            # Painting what he feels takes some of the weight off.
            self.inner.emotions.sadness *= 0.75
            self.inner.emotions.add(calm=0.1, pride=0.05 + 0.02 * p.skill)
            self.log_event("painted", painting=p.id, title=p.title, subject=p.subject, importance=5)
            self.milestone("first painting", painting=p.id, title=p.title)
        level = act.finish(self, run.plan, spent)
        if level:
            hobby = act.HOBBY_FOR[run.plan.kind]
            # Level 1 is nice; level 5 is a milestone in his life.
            self.log_event("skill_up", hobby=hobby, level=level, importance=min(7, 3 + level))
        self.run = None
        self.pose = None
        self.activity = "Deciding what to do"

    def _cancel_run(self) -> None:
        self.awaiting = None
        if self.run and self.run.plan.kind == "sleep":
            self.inner.sleeping = False
        self.run = None
        self.target = None
        self.pose = None

    def approach_point(self, obj: WorldObject) -> Vec2:
        """Stop just short of the object, on the side he's coming from.

        Furniture has a front: he stands facing the canvas or the mirror, not behind it.
        """
        if obj.kind in ("easel", "dresser"):
            r = INTERACT_RADIUS[obj.kind] + 0.35
            return Vec2(obj.x + math.sin(obj.rotation) * r, obj.z + math.cos(obj.rotation) * r)
        dx, dz = self.body.x - obj.x, self.body.z - obj.z
        d = math.hypot(dx, dz) or 1.0
        r = INTERACT_RADIUS[obj.kind] * obj.scale
        return Vec2(obj.x + dx / d * r, obj.z + dz / d * r)

    # ------------------------------------------------------------------ surprises

    def _surprise(self, sid: str) -> Surprise | None:
        return next((s for s in self.surprises if s.id == sid), None)

    def _update_surprises(self, hours: float) -> None:
        self.surprises = [s for s in self.surprises if s.expires > self.game_hours]
        flowers = [(o.x, o.z) for o in self.objects.values() if o.kind == "flower"]
        new = spawn(
            rng=self.rng,
            hours=hours,
            now=self.game_hours,
            time_of_day=self.time_of_day,
            overcast=self.overcast,
            boredom=self.inner.emotions.boredom,
            active=self.surprises,
            flower_spots=flowers,
            turtle=(self.body.x, self.body.z),
            next_id=self.surprise_counter,
            seeds_on_ground=sum(o.kind == "seed" for o in self.objects.values()),
        )
        for s in new:
            self.surprise_counter += 1
            self.surprises.append(s)
            if s.kind == "seed":
                self.objects[s.id] = WorldObject(
                    s.id, "seed", s.x, s.z, self.rng.uniform(0, math.tau), 1.0, 0
                )
                self.objects_version += 1
            if s.kind == "shooting_star":
                self._maybe_notice_star(s)
            elif (
                self.run
                and self.run.plan.kind not in ("sleep", "see_surprise")
                and not self.run.by_owner
                and math.hypot(s.x - self.body.x, s.z - self.body.z) < NOTICE_DISTANCE
            ):
                self._cancel_run()  # something caught his eye

    def _maybe_notice_star(self, s: Surprise) -> None:
        if self.inner.sleeping:
            return
        chance = 1.0 if self.pose == "look_up" else 0.35
        if self.rng.random() >= chance:
            return
        s.seen = True
        nov = self.inner.familiarity.novelty("shooting_star", self.game_hours)
        self.inner.familiarity.bump("shooting_star", self.game_hours)
        self.inner.emotions.add(joy=0.5 * nov, curiosity=0.2)
        self.log_event("saw_shooting_star", importance=8)

    # ------------------------------------------------------------------ events

    def log_event(self, kind: str, /, importance: int = 1, **data: Any) -> None:
        if kind in NOTABLE_EVENTS:
            self.notable = True
        self.pending_events.append(
            WorldEvent(kind, self.day, round(self.time_of_day, 3), data, importance)
        )

    def drain_events(self) -> list[WorldEvent]:
        events, self.pending_events = self.pending_events, []
        return events

    def catch_up(self, seconds_away: float) -> None:
        """The server was off. Time kept passing in the world; he slept through it."""
        if seconds_away <= 0:
            return
        game_hours = seconds_away * REAL_TIME_SCALE if self.time_scale > 0 else 0.0
        self._advance_clock(game_hours)
        self.inner.sleeping = True
        remaining = game_hours
        while remaining > 0:
            step = min(remaining, 0.5)
            self.game_hours += step
            self.inner.update(
                step,
                now=self.game_hours,
                place_key=cell_key(self.body.x, self.body.z),
                storm=False,
                sheltered=True,
            )
            remaining -= step
        self.inner.sleeping = False
        self.run = None
        self.pose = None
        self.drive = DriveInput()
        self.emote = None
        self.body.speed = 0.0
        self.body.action = "idle"
        self.activity = "Just woke up"
        self.log_event(
            "woke_up",
            seconds_away=round(seconds_away),
            game_hours=round(game_hours, 2),
            importance=3 if game_hours > 24 else 1,
        )

    # ------------------------------------------------------------------ commands

    def _interrupted(self) -> None:
        """You moved him (a debug control). It doesn't touch his feelings: he isn't a pet,
        and his happiness comes from his own world, not from you."""
        if self.inner.sleeping:
            self.inner.sleeping = False
            self.show_expression("surprised", 1.5)

    def walk_to(self, x: float, z: float) -> None:
        self._interrupted()
        self._cancel_run()
        self.target = Vec2(x, z)
        self.activity = "Wandering"

    def visit(self, object_id: str) -> bool:
        obj = self.objects.get(object_id)
        if obj is None:
            return False
        kind = act.OBJECT_ACTIVITY.get(obj.kind)
        if kind is None:
            return False
        self._interrupted()
        self._cancel_run()
        if kind == "see_surprise":
            plan = act.Candidate(
                kind, f"surprise:{obj.kind}", self.approach_point(obj), surprise_id=obj.id
            )
        else:
            plan = act.Candidate(kind, obj.id, self.approach_point(obj), object_id=obj.id)
        act.score(self, plan)
        self._start_run(plan, by_owner=True)
        return True

    def set_drive(self, forward: float, turn: float, run: bool) -> None:
        self.drive = DriveInput(forward, turn, run)
        self.drive_remaining = DRIVE_TIMEOUT if self.drive.active else 0.0
        if self.drive.active:
            self._interrupted()

    def play_emote(self, kind: EmoteKind, force: bool = False) -> None:
        if self.emote and not force:
            return
        self.emote = Emote(kind, 0.0, EMOTE_DURATION[kind])

    def show_expression(self, expression: Expression, seconds: float = 4.0) -> None:
        self.expression_override = expression
        self.expression_timer = seconds

    def set_weather(self, weather: Weather, instant: bool = False) -> None:
        self.weather = weather
        self.auto_weather = False
        if instant:
            self.overcast = OVERCAST[weather]

    def set_autonomy(self, enabled: bool) -> None:
        self.autonomous = enabled
        if not enabled and self.run and not self.run.by_owner:
            self._cancel_run()

    # ------------------------------------------------------------------ views

    def expression(self) -> str:
        if self.expression_override:
            return self.expression_override
        if self.inner.sleeping:
            return "sleeping"
        felt = expression_for(self.inner.emotions)
        if felt:
            return felt
        return "sleepy" if is_night(self.time_of_day) and self.body.action == "idle" else "content"

    def inner_view(self) -> dict[str, Any]:
        inner, now = self.inner, self.game_hours
        run = self.run
        return {
            "emotions": inner.emotions.as_dict(),
            "needs": inner.needs.as_dict(),
            "mood": round(inner.mood, 3),
            "moodLabel": mood_label(inner.mood, inner.emotions),
            "doing": (
                {
                    "kind": run.plan.kind,
                    "phase": run.phase,
                    "reason": "you asked" if run.by_owner else run.plan.reason,
                }
                if run
                else None
            ),
            "skills": {h: lvl for h in inner.skills if (lvl := inner.skill_level(h)) > 0},
            "favorites": [
                {"x": x, "z": z, "attachment": round(a, 2)}
                for key, a in inner.places.favorites(now)
                for x, z in [cell_center(key)]
            ],
            "autonomous": self.autonomous,
            "beliefs": self.beliefs,
            "thinking": self.awaiting is not None,
        }

    def snapshot(self) -> dict[str, Any]:
        """What the browser needs to render this instant."""
        return {
            "type": "state",
            "day": self.day,
            "timeOfDay": self.time_of_day,
            "timeScale": self.time_scale,
            "weather": self.weather,
            "autoWeather": self.auto_weather,
            "overcast": self.overcast,
            "body": asdict(self.body),
            "target": asdict(self.target) if self.target else None,
            "emote": asdict(self.emote) if self.emote else None,
            "expression": self.expression(),
            "pose": self.pose,
            "activity": self.activity,
            "inner": self.inner_view(),
            "surprises": [s.to_wire() for s in self.surprises],
            "companions": [c.to_wire() for c in self.companions.values()],
            "outfit": self.outfit,
            "latestPainting": self.latest_painting,
            "openRequest": (r.to_wire() if (r := self.open_request()) else None),
            "name": self.name,
            "thought": {"text": self.thought, "seq": self.thought_seq} if self.thought else None,
        }

    def objects_message(self) -> dict[str, Any]:
        return {
            "type": "objects",
            "version": self.objects_version,
            "objects": [o.to_wire() for o in self.objects.values()],
        }

    # ------------------------------------------------------------------ persistence

    def to_dict(self) -> dict[str, Any]:
        """Persistent state (objects are stored separately in their own table).

        An in-progress activity isn't saved; he simply decides again after a restart.
        """
        return {
            "day": self.day,
            "time_of_day": self.time_of_day,
            "time_scale": self.time_scale,
            "game_hours": self.game_hours,
            "weather": self.weather,
            "auto_weather": self.auto_weather,
            "overcast": self.overcast,
            "hours_until_weather_change": self.hours_until_weather_change,
            "body": asdict(self.body),
            "target": asdict(self.target) if self.target and not self.run else None,
            "activity": self.activity,
            "autonomous": self.autonomous,
            "surprise_counter": self.surprise_counter,
            "companions": [c.to_dict() for c in self.companions.values()],
            "milestones": self.milestones,
            "wardrobe": self.wardrobe,
            "outfit": self.outfit,
            "painting_counter": self.painting_counter,
            "latest_painting": self.latest_painting,
            "counts": dict(self.counts),
            "unlocks": sorted(self.unlocks),
            "requests": [asdict(r) for r in self.requests],
            "request_counter": self.request_counter,
            "last_sample_hour": self.last_sample_hour,
            "name": self.name,
            "beliefs": self.beliefs,
            "thought": self.thought,
            "thought_seq": self.thought_seq,
            "last_reflection_wall": self.last_reflection_wall,
            "inner": self.inner.to_dict(self.game_hours),
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], objects: list[WorldObject], rng: random.Random | None = None
    ) -> "World":
        game_hours = data.get("game_hours", 0.0)
        inner = InnerLife.from_dict(data["inner"], game_hours) if "inner" in data else None
        w = cls(objects, rng, inner)  # a pre-M3a world gets a newly born personality
        w.day = data["day"]
        w.time_of_day = data["time_of_day"]
        w.time_scale = data["time_scale"]
        w.game_hours = game_hours
        w.weather = data["weather"]
        w.auto_weather = data["auto_weather"]
        w.overcast = data["overcast"]
        w.hours_until_weather_change = data["hours_until_weather_change"]
        w.body = TurtleBody(**data["body"])
        w.target = Vec2(**data["target"]) if data.get("target") else None
        w.activity = data.get("activity", w.activity)
        w.autonomous = data.get("autonomous", True)
        w.surprise_counter = data.get("surprise_counter", 0)
        if "companions" in data:  # older worlds keep the neighbors spawned in __init__
            w.companions = {c["id"]: Companion(**c) for c in data["companions"]}
        w.milestones = data.get("milestones", {})
        w.wardrobe = data.get("wardrobe", w.wardrobe)
        w.outfit = data.get("outfit", w.outfit)
        w.painting_counter = data.get("painting_counter", 0)
        w.latest_painting = data.get("latest_painting")
        w.counts = Counter(data.get("counts", {}))
        w.unlocks = set(data.get("unlocks", []))
        w.name = data.get("name")
        w.beliefs = data.get("beliefs", [])
        w.thought = data.get("thought")
        w.thought_seq = data.get("thought_seq", 0)
        w.last_reflection_wall = data.get("last_reflection_wall", 0.0)
        w.requests = [wishes.Request(**r) for r in data.get("requests", [])]
        w.request_counter = data.get("request_counter", 0)
        w.last_sample_hour = data.get("last_sample_hour", int(game_hours))
        return w
