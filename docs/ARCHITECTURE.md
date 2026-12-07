# Architecture

```
Browser (React + R3F)          renders state, plays animations, sends owner messages. No secrets.
        │  WebSocket (state deltas) + REST (chat, journal, approvals)
FastAPI server                 the authority
  ├─ World simulation          clock, weather, turtle body, navigation, objects (~5 Hz)
  ├─ Agent brain               event-driven: perceive → recall → decide → act → evaluate → reflect
  ├─ Tool layer                schema-validated; the only way the brain affects anything
  ├─ Memory (SQLite + vectors) identity, episodes, reflections, goals, lessons, conversations, journal
  └─ Budget governor           $/month cap, calls/hour, model routing, kill switch
Dev worker (isolated)          git worktree → turtle/* branch → PR → CI (no secrets) → human approval
```

## Principles

1. **The server owns the world.** The turtle lives whether or not a browser is open. The client
   interpolates between server ticks. Downtime is "sleep"; he wakes knowing how long he was out.
2. **World building is data; new capabilities are code.** Building ponds, gardens, houses, and paths
   uses validated tools over a library of parametric parts that he composes into his own blueprints.
   Anything the part library can't express becomes a dev goal → PR → CI → approval.
3. **Event-driven, not per-frame.** The LLM is called only when an action finishes or fails, something
   notable happens, the owner speaks, or a heartbeat fires. Walking and animation are pure simulation.
4. **Owner messages are input, not commands.** A suggestion becomes a candidate goal he may adopt,
   defer, or decline based on his interests.
5. **Personality drifts slowly.** A fixed core seed plus bounded per-reflection updates to traits and
   interests, so he develops without becoming someone else.

## Server layout (M2)

- `server/app/sim/` — the simulation: terrain, motion, weather, objects, and `World` (clock,
  weather, the turtle's body, interactions). Plain synchronous Python, fully unit-tested.
- `server/app/store.py` — SQLite: `meta` (world state), `objects`, and an append-only `events` log
  (`born`, `woke_up`, `new_day`, `weather_changed`, `arrived`, `interacted`). That log becomes the
  raw material for the turtle's memory in M3.
- `server/app/runtime.py` — ticks the world at 10 Hz, saves every 5 s and on shutdown, streams
  snapshots to every connected browser. On startup it "catches up" for the time the server was off.
- `server/app/commands.py` — every browser message is validated (pydantic, discriminated union,
  bounded finite numbers, no extra fields) before it touches the world.
- `/ws` rejects connections from any origin other than the local UI, so other websites can't
  drive the turtle through your browser.

### Inner life (M3a)

`server/app/inner/` holds his feelings and choices. It's deterministic given an RNG and runs on
game time.

- `feelings.py`: emotions, needs, personality, baselines, mood, and the face for each feeling.
- `familiarity.py`: per-key familiarity that grows with repetition and decays with time apart.
  Novelty = floor + (1 − floor)·e^(−k·familiarity). Activity familiarity weighs 70% and the specific
  target 30%, so "a different flower" still counts as "flowers again".
- `places.py`: attachment per 4×4 cell, built from good moments; his top cells are his favorites.
- `mind.py`: `InnerLife` ties these together, with taste learning (prediction error with a slow pull
  back toward his nature) and hobby skills.
- `activities.py`: the catalog, candidate generation, a utility score shaped by emotion and
  personality (a sad homebody seeks comfort, a sad adventurer seeks joy), and a softmax pick. In M3b
  the LLM takes over choosing. This scorer stays as his autopilot and as the fallback when the budget
  runs out.
- `surprises.py`: rare world events; boredom makes them a little more frequent.
- `simulate.py`: headless life simulation. `tests/test_wellbeing.py` simulates 14 days for several
  personalities and fails the build if he spirals, stays sad, gets stuck on one activity, or stops
  sleeping.

### Phase A: his own life

- `companions.py`: the frog, songbirds and rabbit. Each has a habitat, schedule, shyness and a trust
  value (the friendship). Time with a friend fills his need for company without habituating, and the
  joy of it scales with trust. Trust never decays below half its peak.
- `wardrobe.py`: items with a feel (sunny, cozy, rainy, festive...), outfit choice by fit + taste +
  freshness; some items are craftable or requestable.
- `art.py`: subject from what matters lately (trusted friends, loved places, recent wonders), palette
  from his emotions, wobble from skill. Saved with his feelings (`paintings` table).
- `wishes.py`: each wish has a trigger grounded in his real history and a grant that changes the world.
  One open request at a time, 3-day cooldown, 10 days before re-asking for something declined. Owner
  notes are logged as `owner_message` memories and deliberately have no effect on his feelings.
- The `mood_log` table samples his emotions and needs once per game hour for research export.

HTTP endpoints are `async` so they run on the event loop alongside the simulation; nothing reads the
world or SQLite from another thread. State-changing endpoints reject foreign origins.

Every experience is logged as an event with an **importance** (1-10) taken from how strongly he
felt it. Vivid moments will be what his M3b memory retrieves first.

### The brain (M3b)

`server/app/brain/`: the LLM reads his feelings; it never sets them.

- **Deciding.** When his instincts are about to choose, `Brain.gate` decides whether this choice gets
  thought over: brain available, not over budget, and either 3 minutes since the last thought or a
  notable event (wake, friendship, milestone, skill-up, answered request...) with at least 60 s gap.
  The world then pauses in `Awaiting` with a shortlist (top 6 by utility, one per activity kind) and
  the brain asks the model to pick one and say his thought. If no answer arrives in 20 s, or the
  answer is invalid, his instincts pick from the same shortlist. He never waits longer.
- **Reflecting** (hourly, wall clock): recent vivid memories in; a summary, up to five first-person
  beliefs, and (once) his chosen name out. Beliefs go into later decision prompts.
- **Phrasing**: a new request's plain-words reason is rewritten in his voice; the template is kept.
- **Prompts** (`prompts.py`): a stable system prompt (his nature, his world, how to answer; cached)
  and a per-call user message: situation in words, beliefs, recalled memories (importance x
  recency, half-life one game day), and the options with how strongly his instincts pull.
- **Budget** (`budget.py`): every call's real cost from reported usage goes into `brain_usage`; a
  call runs only if its worst case fits today's allowance (cap / 30) and the month's remainder.
- **Safety**: the API key is read from `server/.env` only and passed straight to the SDK client,
  never into the process environment. Tests point settings at a nonexistent file (conftest), so the
  test suite can never spend money. A rejected key stops the brain until restart; other errors rest
  it for two minutes.

### Shared formulas

Terrain height and sun position are computed on both sides: the server to place the turtle, the
client to draw the hills under him. `shared/parity.json` holds sample outputs generated by
`server/scripts/gen_parity.py`. A Python test fails if the file is stale, and a TypeScript test
fails if the client disagrees with it.

## Client layout

- `client/src/sim/` — rendering math: terrain height (parity-tested), lighting, expressions, shared types.
- `client/src/net/connection.ts` — WebSocket with reconnect/backoff; typed commands and messages.
- `client/src/state/world.ts` — zustand store that mirrors server snapshots and smooths the turtle's
  motion between them (extrapolate, then glide). Commands are sent to the server, never applied locally.
- `client/src/turtle/Turtle.tsx` — procedural turtle. Reads the store each frame; swappable for a
  rigged GLB later.
- `client/src/world/` — terrain, pond, props, atmosphere (sky, sun/moon, fog, stars, clouds, rain),
  follow camera, simulation driver.
- `client/src/ui/HUD.tsx` — status, time and weather controls.

`WorldObject` is the shared shape for everything in the world. The server generates the starter
meadow once and persists it; the turtle's build tools will add to it in M5 (`createdBy: "turtle"`).
