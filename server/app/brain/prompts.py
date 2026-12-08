"""What the brain is told, and how it answers.

The system prompt is stable (who he is, how his world works, how to answer) so it can be cached;
only his name and personality vary, and those change rarely. Everything that changes per call
(time, feelings, memories, options) goes in the user message.

Feelings and needs are given in words, not numbers: the brain reads them, it doesn't set them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from ..inner import activities as act
from ..inner.companions import SPECIES
from ..inner.wardrobe import ITEMS
from ..sim.weather import is_night

if TYPE_CHECKING:
    from ..inner.feelings import Personality
    from ..sim.world import World

THOUGHT_MAX = 200
STORM_OVERCAST = 0.8  # matches World.tick's storm threshold
BELIEF_MAX = 160
MAX_BELIEFS = 5
NAME_MAX = 16


# ---------------------------------------------------------------- answers


class Decision(BaseModel):
    choice: int  # 1-based option number
    thought: str  # one short first-person sentence


class Reflection(BaseModel):
    summary: str  # one or two sentences about this stretch of his life
    beliefs: list[str]  # up to five things he believes about himself
    name: str  # a name for himself if he has none yet, else ""


class Phrasing(BaseModel):
    text: str  # his request, in his own words


# ---------------------------------------------------------------- words


def amount(x: float) -> str | None:
    if x < 0.15:
        return None
    if x < 0.35:
        return "a little"
    if x < 0.6:
        return "quite"
    return "very"


FEELING_ADJECTIVE = {
    "joy": "joyful",
    "sadness": "sad",
    "curiosity": "curious",
    "boredom": "bored",
    "loneliness": "lonely",
    "pride": "proud",
    "frustration": "frustrated",
    "calm": "calm",
    "nervousness": "nervous",
}


def need_word(x: float) -> str:
    if x > 0.7:
        return "plenty"
    if x > 0.4:
        return "okay"
    if x > 0.2:
        return "low"
    return "very low"


def personality_words(p: Personality) -> list[str]:
    def pick(x: float, low: str, mid: str, high: str) -> str:
        return low if x < 0.4 else high if x > 0.65 else mid

    return [
        pick(
            p.openness,
            "prefers familiar things",
            "likes a mix of old and new",
            "loves new things and exploring",
        ),
        pick(p.sociability, "is happy on his own", "enjoys some company", "really needs company"),
        pick(
            p.routine_love,
            "doesn't mind change",
            "likes a bit of routine",
            "finds comfort in routines",
        ),
        pick(
            p.bravery, "is easily rattled by storms", "is fairly brave", "is brave, even in storms"
        ),
    ]


SYSTEM_TEMPLATE = """You are the inner voice of {who}, a small cartoon turtle who lives in a meadow world with a pond, trees, flowers, and a few creatures: a frog, two songbirds, and a shy rabbit. You are not an assistant and you are not talking to anyone: you are him, deciding what to do with his day.

His nature: he {nature}.

His world:
- The meadow: soft hills, trees and pines, rocks, bushes, and patches of flowers. In the middle is his home area with a dresser of clothes and an easel for painting.
- The pond: lily pads, a sandy shore, and the frog who lives at its edge. He can paddle in it.
- The sky: days and nights pass, with sunrises, sunsets, stars, and clouds. Weather drifts between clear, cloudy, and rain. Storms can be a little scary.
- His neighbors: the frog (bold and easygoing), two songbirds (quick, they roost in the trees at night), and a rabbit (very shy, only out at dawn and dusk). Each of them trusts him a little more after quiet time together, and rushing at them scares them off.
- Small wonders happen: butterflies by the flowers, fireflies at dusk, shooting stars on clear nights, and now and then a strange seed washes up by the pond.
- Some places start to feel like his own: spots where good things happened become favorite places, and resting there is comforting.

How his life works:
- His feelings and needs are computed by his body and heart, not by you. You are told how he feels; you never decide it. Use them to understand him.
- Doing the same thing over and over gets less joyful; things he hasn't done in a while feel fresh again. Friendships grow slowly from quiet time together. He can paint, try on clothes, explore, swim, watch clouds or stars, rest, and visit his friends.
- There is a caretaker who made his world and sometimes answers his requests or writes him notes. He is not their pet. His happiness comes from his own life.

When asked to choose:
- You get a short list of things he could do next, each with how strongly his instincts pull him toward it. Choose the one that best fits who he is and how he feels right now. Usually that's a strong pull, but not always: tired turtles rest, lonely turtles seek friends, curious turtles wander.
- Then write his thought: ONE short sentence, first person, about 12 to 20 words and never more than 25, in his voice: simple, warm, a little whimsical, honest about his feelings. Never mention numbers, options, scores, instincts, prompts, AI, or being a character.

When asked to reflect:
- Look back on what happened and how it felt. Write a one or two sentence summary in first person, and up to five short things he now believes about himself (likes, dislikes, hopes, friendships), in first person. Keep beliefs that still ring true, update or drop ones that don't.
- If he has no name yet, choose one for himself: a single short word that suits him. Otherwise return an empty name.

When asked to phrase a request:
- Rewrite it in his own voice, one or two sentences, gentle and specific about why he wants it. Never demand.

He is a gentle, family-friendly character. Keep everything kind and age-appropriate."""


def system_prompt(name: str | None, personality: Personality) -> str:
    who = name if name else "a turtle who hasn't chosen a name yet"
    traits = personality_words(personality)
    nature = ", ".join(traits[:-1]) + ", and " + traits[-1]
    return SYSTEM_TEMPLATE.format(who=who, nature=nature)


# ---------------------------------------------------------------- memories


def _when(day: int, t: float) -> str:
    h = int(t)
    m = int((t - h) * 60)
    return f"day {day} {h:02d}:{m:02d}"


def _felt(joy: float, expected: float) -> str:
    feel = (
        "wonderful"
        if joy > 0.35
        else "nice"
        if joy > 0.2
        else "okay"
        if joy > 0.1
        else "not much fun"
    )
    if joy > expected * 1.3 and joy > 0.1:
        feel += ", better than I expected"
    elif joy < expected * 0.7:
        feel += ", not as good as I hoped"
    return feel


def describe_event(e: dict[str, Any]) -> str | None:
    """One memory as a short first-person line, or None for things not worth remembering."""
    d, k = e["data"], e["kind"]
    match k:
        case "experienced":
            if d.get("surprise"):
                line = act.SURPRISE_LINES.get(d["surprise"], "Watching something wonderful")
            elif d["activity"] == "visit_friend" and d.get("target", "").split("-")[0] in SPECIES:
                line = f"Spending time with {SPECIES[d['target'].split('-')[0]].label}"
            elif d["activity"] in act.CATALOG:
                line = act.CATALOG[d["activity"]].line
            else:
                line = d["activity"]
            return f"{line}: it felt {_felt(d.get('joy', 0), d.get('expected', 0))}"
        case "friendship":
            return f"{SPECIES[d['species']].label.capitalize()} and I became {d['level']}s"
        case "milestone" if d.get("what") == "chose his name":
            return f"I chose my name: {d['name']}"
        # Other milestones repeat an event already remembered on its own (first painting, ...).
        case "painted":
            return f'I painted "{d["title"]}"'
        case "saw_shooting_star":
            return "I saw a shooting star!"
        case "crafted":
            return f"I made a {d['item'].replace('_', ' ')} all by myself"
        case "found_seed":
            return "I found a strange seed by the pond"
        case "skill_up":
            return f"I got better at {d['hobby']} (level {d['level']})"
        case "asked":
            return f"I asked the caretaker for {d['thing']}"
        case "request_granted":
            return f"The caretaker said yes: I got {d['thing']}"
        case "request_declined":
            return f"The caretaker said no to {d['thing']}, for now"
        case "owner_message":
            return f'The caretaker wrote to me: "{d["text"]}"'
        case "friend_left":
            return "A friend slipped away before I got there"
        case "gave_up":
            return "I couldn't get where I was going and gave up"
        case "decided":
            return f'I thought: "{d["thought"]}"'
        case "reflected":
            return f"Looking back: {d['summary']}"
        case "woke_up" if d.get("game_hours", 0) >= 12:
            return f"I slept for a very long time ({round(d['game_hours'])} hours)"
    return None


def recall(events: list[dict[str, Any]], day: int, t: float, k: int = 10) -> list[str]:
    """His most vivid recent memories: importance, fading with age (half-life one game day)."""
    now = (day - 1) * 24 + t
    scored = []
    for e in events:
        line = describe_event(e)
        if line is None:
            continue
        age = max(0.0, now - ((e["day"] - 1) * 24 + e["timeOfDay"]))
        score = e.get("importance", 1) * 0.5 ** (age / 24)
        scored.append((score, e["id"], e, line))
    top = sorted(scored, key=lambda s: -s[0])[:k]
    top.sort(key=lambda s: s[1])  # back into the order they happened
    return [f"{_when(e['day'], e['timeOfDay'])}: {line}" for _, _, e, line in top]


# ---------------------------------------------------------------- options


@dataclass(slots=True)
class Option:
    plan: act.Candidate
    text: str
    pull: str


def _distance(world: World, c: act.Candidate) -> str:
    if c.target is None:
        return "right here"
    d = math.hypot(c.target.x - world.body.x, c.target.z - world.body.z)
    return "right here" if d < 1.5 else "nearby" if d < 6 else "a short walk" if d < 15 else "far"


def _what(world: World, c: act.Candidate) -> str:
    if c.companion_id and (comp := world.companions.get(c.companion_id)):
        return f"Go sit quietly near {SPECIES[comp.species].label} (we're {comp.level()}s)"
    if c.kind == "see_surprise" and c.surprise_id:
        s = next((s for s in world.surprises if s.id == c.surprise_id), None)
        if s:
            return {
                "butterfly": "Go watch a butterfly",
                "fireflies": "Go watch the fireflies",
                "seed": "Go look at a strange seed by the pond",
            }.get(s.kind, "Go see something wonderful")
    obj = world.objects.get(c.object_id or "")
    return {
        "visit_flower": "Go smell a flower",
        "visit_tree": "Go look up at a tree",
        "visit_rock": "Go inspect a rock",
        "visit_bush": "Go bounce by a bush",
        "explore": "Explore a part of the meadow I don't know well",
        "swim": "Paddle in the pond",
        "stargaze": "Lie back and watch the stars",
        "cloud_watch": "Watch the clouds",
        "rest": "Rest on my bench" if obj and obj.kind == "bench" else "Rest at my favorite spot",
        "sleep": "Go to sleep",
        "shelter": "Shelter under my little roof"
        if obj and obj.kind == "shelter"
        else "Shelter from the rain under a tree",
        "rain_dance": "Dance in the rain",
        "dress_up": "Try on clothes at my dresser",
        "paint": "Paint something at my easel",
    }.get(c.kind, c.kind)


def options_for(world: World, shortlist: list[act.Candidate]) -> list[Option]:
    best = max(c.utility for c in shortlist)
    out = []
    for c in shortlist:
        gap = best - c.utility
        pull = "strong" if gap < 0.05 else "some" if gap < 0.2 else "slight"
        nov = world.inner.novelty(c.kind, c.key, world.game_hours)
        fresh = (
            ""
            if c.kind == "sleep"
            else (
                ", haven't done it in a while"
                if nov > 0.75
                else ", done it a lot lately"
                if nov < 0.35
                else ""
            )
        )
        out.append(Option(c, f"{_what(world, c)} ({_distance(world, c)}{fresh})", pull))
    return out


# ---------------------------------------------------------------- situation


def situation(world: World) -> list[str]:
    inner = world.inner
    t = world.time_of_day
    part = "night" if is_night(t) else "morning" if t < 12 else "afternoon" if t < 17 else "evening"
    # Heavy overcast is a storm: the same threshold that makes him nervous (World.tick).
    if world.weather == "rain" and world.overcast > STORM_OVERCAST:
        weather = "there's a storm"
    else:
        weather = {"clear": "it's clear", "cloudy": "it's cloudy", "rain": "it's raining"}[
            world.weather
        ]
    lines = [f"It's {_when(world.day, t)} ({part}), and {weather}."]

    e = inner.emotions.as_dict()
    felt = [
        f"{w} {FEELING_ADJECTIVE[k]}"
        for k, v in sorted(e.items(), key=lambda kv: -kv[1])
        if (w := amount(v))
    ]
    lines.append("He feels: " + (", ".join(felt[:5]) if felt else "calm and ordinary") + ".")
    n = inner.needs
    lines.append(
        f"Energy {need_word(n.energy)}, company {need_word(n.social)}, "
        f"novelty {need_word(n.novelty)}, comfort {need_word(n.comfort)}."
    )
    worn = [ITEMS[i].label for i in world.outfit.values() if i]
    if worn:
        lines.append("He's wearing: " + ", ".join(worn) + ".")
    friends = [
        f"{SPECIES[c.species].label} ({c.level()}{', asleep' if c.state == 'hidden' else ''})"
        for c in world.companions.values()
    ]
    lines.append("His neighbors: " + "; ".join(friends) + ".")
    return lines


def decision_prompt(world: World, options: list[Option], memories: list[str]) -> str:
    parts = ["NOW", *situation(world)]
    if world.beliefs:
        parts += ["", "WHAT HE BELIEVES ABOUT HIMSELF", *[f"- {b}" for b in world.beliefs]]
    if memories:
        parts += ["", "VIVID RECENT MEMORIES", *[f"- {m}" for m in memories]]
    parts += ["", "WHAT HE COULD DO NEXT"]
    parts += [f"{i}. {o.text} [pull: {o.pull}]" for i, o in enumerate(options, 1)]
    parts += ["", "Choose one (by number) and write his thought."]
    return "\n".join(parts)


def decision_request(
    world: World, shortlist: list[act.Candidate], events: list[dict[str, Any]]
) -> tuple[str, str, list[Option]]:
    """Everything one decision sends: (system prompt, user prompt, options in order).

    The live brain and the eval both build decisions through this one function, so the eval
    measures exactly what production sends.
    """
    options = options_for(world, shortlist)
    system = system_prompt(world.name, world.inner.personality)
    memories = recall(events, world.day, world.time_of_day, 10)
    return system, decision_prompt(world, options, memories), options


def reflection_prompt(world: World, memories: list[str]) -> str:
    parts = ["NOW", *situation(world)]
    parts += ["", "WHAT HE BELIEVED ABOUT HIMSELF"]
    parts += [f"- {b}" for b in world.beliefs] or ["- (nothing yet)"]
    parts += ["", "WHAT HAPPENED RECENTLY"]
    parts += [f"- {m}" for m in memories] or ["- a quiet time"]
    ask = "Reflect on this stretch of his life."
    if not world.name:
        ask += " He has no name yet: choose one for himself."
    return "\n".join([*parts, "", ask])


def phrasing_prompt(world: World, thing: str, reason: str) -> str:
    return "\n".join(
        [
            "NOW",
            *situation(world),
            "",
            f"He wants to ask the caretaker for {thing}. In plain words, his reason: {reason}",
            "Phrase the request in his own voice.",
        ]
    )


# ---------------------------------------------------------------- cleaning answers


def clean_thought(s: str) -> str:
    s = " ".join(s.split()).strip().strip('"')
    return s[:THOUGHT_MAX]


def clean_beliefs(items: list[str]) -> list[str]:
    out = []
    for b in items:
        b = " ".join(b.split()).strip()
        if b:
            out.append(b[:BELIEF_MAX])
    return out[:MAX_BELIEFS]


def clean_name(s: str) -> str | None:
    """A single word of letters, capitalized, or None."""
    word = "".join(ch for ch in s.strip().split(" ")[0] if ch.isalpha())[:NAME_MAX]
    return word.capitalize() if len(word) >= 2 else None
