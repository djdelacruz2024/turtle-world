# 🐢 Turtle World

[![CI](https://github.com/djdelacruz2024/turtle-world/actions/workflows/ci.yml/badge.svg)](https://github.com/djdelacruz2024/turtle-world/actions/workflows/ci.yml)

An autonomous AI turtle who lives in a persistent 3D world, decides what to do on his own,
remembers his life, builds his own environment, and (eventually) improves his own source code
through pull requests that a human approves.

This is not a game with scripted NPC behavior. The goal is a real agent: perception, memory,
goals, reflection, and tools, running on a budget, inside a world that persists.

## Status

| Milestone | What | State |
|---|---|---|
| M0 | Monorepo, tooling, CI | ✅ |
| M1 | 3D world + procedural turtle (animation, expressions, day/night, weather, camera) | ✅ |
| M2 | Authoritative server simulation + SQLite persistence + WebSocket sync | ✅ |
| M3a | Inner life: emotions, needs, mood, diminishing joy, tastes, skills, favorite places, surprises | ✅ |
| Phase A | Companions and friendships, wardrobe, art easel and gallery, requests with your replies, milestones, research export | ✅ |
| M3b | AI brain: chooses with his feelings and memories, reflects, names himself, phrases requests, on a hard budget | ✅ |
| M4 | Owner interaction: chat, journal, goals, activity feed | |
| M5 | Autonomous world building | |
| M6 | GitHub: reads his own repo, commits his dev journal | |
| M7 | Autonomous software development via PRs with human approval | |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design.

## Run it

Requirements: Node 24+, Python 3.12+.

**One-time setup:**

```bash
cd server
python -m venv .venv
.venv/Scripts/activate   # or: source .venv/bin/activate
pip install -e ".[dev]"
cd ../client
npm install
```

**Every day: one command, one window.** On Windows, double-click `run-turtle.cmd`, or run
`.\run-turtle.cmd` from the repo root. It builds the viewer, starts the world server, and opens
http://127.0.0.1:8000 as soon as the server is ready. Close the window (or press Ctrl+C) to stop him. On macOS/Linux:

```bash
(cd client && npx vite build) && cd server && .venv/bin/uvicorn app.main:app --port 8000
```

**Always on, no window (Windows).** Run `install-autostart.cmd` once. From then on he starts
hidden in the background every time you log in, and http://127.0.0.1:8000 just works (bookmark it).
`start-turtle-background.cmd` starts him now, `stop-turtle.cmd` stops him, and
`install-autostart.cmd remove` undoes the login start. Server output goes to `server/data/server.log`.
He doesn't need to run all the time: when the server starts, it catches up on the time it was off.

**Working on the viewer? Use two terminals** so code changes show up instantly:

```bash
cd server && uvicorn app.main:app --port 8000   # terminal 1: the world
cd client && npm run dev                        # terminal 2: http://localhost:5173, live reload
```

The server owns the world and keeps simulating with no browser open. The world is saved to
`server/data/turtle.db` every 5 seconds and on shutdown. Stop the server and start it later,
and he wakes up where he was. Time kept passing while he slept (one game hour per real minute).
Delete that file to start a brand-new world.

### Controls

- Click the ground to send him somewhere; click a tree, rock, bush, or flower to visit it.
- Drag to orbit, scroll to zoom.
- WASD / arrow keys to drive him yourself, Shift to run, Space to hop.
- The panel lets you change time speed, scrub the time of day, set weather, and try expressions.

## His inner life (M3a)

He feels, needs, learns what he likes, and decides what to do on his own. No AI calls yet.
That part is rules and math, so it's free and testable. The panel on the right shows how he
feels and *why* he's doing what he's doing.

- **Emotions** (joy, sadness, curiosity, boredom, loneliness, pride, frustration, calm, nervousness)
  spike on events and fade back to a baseline set by his personality. **Mood** is the slow average.
- **Needs** (energy, company, novelty, comfort) drain over time and push his emotions.
- **The same thing gets old.** Repeating an activity wears its novelty down; time apart restores
  it. He also spends less time on things that no longer feel fresh. Familiar things still
  *comfort* him, even when they stop being exciting.
- **Boredom is not sadness.** It makes him restless and exploratory. Sadness comes from real
  causes: disappointment, failure, missing you.
- **He learns tastes**: better than expected makes him like it more, and worse makes him like it less.
- **Hobbies level up** (stargazing, swimming, gardening, exploring, cloud watching). Skill keeps a
  hobby rewarding after the novelty is gone.
- **Favorite places** form where good things happened; he goes back there to rest and sleep.
- **Surprises**: butterflies, fireflies at dusk, shooting stars, strange seeds by the pond.
- **He is not a pet.** Your presence and clicks never change his feelings. His happiness comes from his own world.
- **Friends of his own**: a frog, two songbirds and a shy rabbit, each with its own habits. Trust grows from
  quiet time together, slowly for shy ones, and that's how his need for company gets met.
- **A wardrobe**: hats, glasses and a scarf, chosen by weather, mood and taste. He weaves his own flower
  crown once he's a good gardener.
- **An art easel**: he paints what's on his mind, in colors that match how he feels, in a naive storybook
  style. Every painting is saved to his **gallery** with how he felt making it.
- **Requests**: when something in his life makes him want something he can't make himself (new paints,
  a bench, a rain shelter...), he asks, at most once every few days. You answer in the **Requests** inbox:
  yes brings it into his world, no is a small disappointment. Your note becomes a memory; it never
  changes his mood.
- **His life**: milestones (first friend, first painting, first wish granted...) and research downloads:
  everything as JSON (`/api/export`) and his feelings hour by hour as CSV (`/api/export/mood.csv`).

Simulate weeks of his life in seconds:

```bash
cd server && python scripts/simulate.py --days 21 --seed 3 --visits 1
```

## Turn on his brain (M3b)

Without an API key he lives on instincts (free). With one, an AI (Claude Haiku 5.5) thinks some of
his choices over and says why in his own voice, reflects on his life about once an hour (choosing
his own name the first time), and puts his requests into his own words.

1. At [console.anthropic.com](https://console.anthropic.com), add **prepaid credits** (e.g. $5)
   with **auto-reload off**. That's the outer safety net: he can never spend more than is loaded.
2. Create an API key.
3. Copy `.env.example` to `server/.env` and paste the key after `ANTHROPIC_API_KEY=`.
   **Only there.** Don't set it as a system environment variable: Claude Code and other programs
   would pick it up.
4. Restart the server. The HUD's *Mind* line shows `AI (Haiku 5.5)` and what he's spent today and
   this month.

Costs: about $0.0003 per decision, at most one every 3 minutes (sooner for notable moments, but never
closer than a minute apart), plus an hourly reflection: roughly **$0.0075 per hour** of running,
about $5.40 a month if left on 24/7. A hard cap (`TURTLE_MONTHLY_BUDGET_USD`, default $5) is checked
against real usage before every call; when the day's share is spent he goes back to instincts until
tomorrow. `TURTLE_KILL_SWITCH=1` stops all calls. `GET /api/mind` lists recent calls and their cost.

See exactly what he'd be sent, for free: `python scripts/preview_brain.py`.

**Demo mode.** Keep `TURTLE_KILL_SWITCH=1` day to day (he lives on instincts, free). For a demo,
set `TURTLE_KILL_SWITCH=0` and `TURTLE_DECISION_SECONDS=45` in `server/.env` and restart the
server: within a minute he pauses to think and a thought bubble appears (about $0.01 per hour).
His name, beliefs, and memories persist while the brain is off, so he's still himself in a demo.

## Does the AI brain choose well? (evaluation)

On 40 real decision moments (5 each: exhausted, storm, sad, lonely, bored, friend nearby, happy,
ordinary), Claude Haiku 5.5 and his rule-based instincts chose from the same options, and a
Claude Sonnet 5.5 judge graded every choice:

| | Instincts | AI brain |
|---|---|---|
| Choice fits his feelings and needs | 62.5% | **81.7%** (+19 pts ± 14) |
| Choice fits his nature | 82.5% | **97.5%** |
| Head-to-head when they chose differently | 19% | **81%** |
| Cost per decision | free | **$0.00015** |

The AI wins most on loneliness and sadness (it goes to sit with the frog instead of smelling
flowers alone). Its one real weakness: it once chose stargazing over sleep while exhausted.
A second round (v2) fixed that in code (exhausted means sleep or rest, full stop) and raised
voice-rule compliance from 86% to 98%. Chasing an apparent side effect then exposed a flaw in the
grading itself: the judge graded identical choices differently depending on the AI's thought
(fix designed, documented). Full method, per-situation results, failures, and caveats:
[server/evals/decisions/RESULTS.md](server/evals/decisions/RESULTS.md). All rounds together cost $2.88.

## Tests

```bash
cd server && pytest                 # simulation, inner life, weeks-long wellbeing, persistence, API, parity
cd client && npm test               # rendering math + parity with the server's terrain
# browser tests (first time: npx playwright install chromium)
cd client && npm run smoke          # needs server + `npm run dev` running; saves screenshots
cd client && npm run e2e:restart    # needs `npm run dev`; hard-kills and restarts its own server
```

## Safety & cost

- API keys and GitHub credentials live only on the server (`server/.env`, gitignored). The browser never sees them.
- The brain runs on a hard monthly dollar cap with a kill switch (`TURTLE_MONTHLY_BUDGET_USD`, `TURTLE_KILL_SWITCH`). At 0 he keeps living on scripted behavior.
- His memory database and your conversations with him are local and never committed.
- When he starts writing code (M7), he can only push to `turtle/*` branches. Merges, dependency changes, deletions, CI changes, and anything touching the safety/budget code require human approval.
