# 🐢 Turtle World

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
| M2 | Authoritative server simulation + SQLite persistence + WebSocket sync | next |
| M3 | Agent brain: perceive → recall → decide → act → reflect, memory, journal, budget, evals | |
| M4 | Owner interaction: chat, journal, goals, activity feed | |
| M5 | Autonomous world building | |
| M6 | GitHub: reads his own repo, commits his dev journal | |
| M7 | Autonomous software development via PRs with human approval | |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the design.

## Run it

Requirements: Node 24+, Python 3.12+.

```bash
# client
cd client
npm install
npm run dev          # http://localhost:5173

# server (only a health check so far — the simulation moves here in M2)
cd server
python -m venv .venv
.venv/Scripts/activate   # or: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload
```

### Controls

- Click the ground to send him somewhere; click a tree, rock, bush, or flower to visit it.
- Drag to orbit, scroll to zoom.
- WASD / arrow keys to drive him yourself, Shift to run, Space to hop.
- The panel lets you change time speed, scrub the time of day, set weather, and try expressions.

## Tests

```bash
cd client && npm test          # simulation unit tests
cd client && npm run smoke     # visual smoke test (needs `npm run dev` running; first: npx playwright install chromium)
cd server && pytest
```

## Safety & cost

- API keys and GitHub credentials live only on the server (`server/.env`, gitignored). The browser never sees them.
- The brain runs on a hard monthly dollar cap with a kill switch (`TURTLE_MONTHLY_BUDGET_USD`, `TURTLE_KILL_SWITCH`). At 0 he keeps living on scripted behavior.
- His memory database and your conversations with him are local and never committed.
- When he starts writing code (M7), he can only push to `turtle/*` branches. Merges, dependency changes, deletions, CI changes, and anything touching the safety/budget code require human approval.
