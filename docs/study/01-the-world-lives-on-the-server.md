# Module 1: The world lives on the server

**The decision:** the turtle's world is simulated on a Python server, not in the browser. The
browser only *draws* what the server says. This is called a **server-authoritative** design.

**Why it matters:** this one choice is what lets him have a life of his own. Everything later
(persistent memory, an AI brain, a budget, an API key that must stay secret) depends on it.

---

## 1. Read

| File | Look at | What it shows |
|---|---|---|
| `server/app/runtime.py` | `_loop` (~line 91) | The heartbeat: 10 times a second, tick the world, save every 5 s, send everyone a snapshot. |
| `server/app/sim/world.py` | `tick` (~line 186), `snapshot` (~801), `catch_up` (~667) | One step of his life; what the browser is told; what happens after the server was off. |
| `server/app/store.py` | `save_world` (~118), `load_world` (~107), `_migrate` (~83) | How his world survives a restart, and how old saves get upgraded. |
| `client/src/state/world.ts` | `interpolate` (~184) | How the browser turns 10 snapshots a second into smooth 60 fps motion. |
| `client/src/net/connection.ts` | `onclose` (~154) | What the browser does when the server goes away. |
| `server/app/main.py` | `ALLOWED_ORIGINS` (~31) and the `/ws` handler | Who is allowed to connect. |

Skim, don't study line by line. You're looking for the *shape*: who owns what, and what flows where.

---

## 2. Predict (write answers down before section 3)

1. The server sends a snapshot every 0.1 s, but your monitor draws ~60 frames per second. If the
   browser just *jumped* the turtle to each new position, what would you see?
2. In `interpolate`, the browser doesn't only move *toward* the last position: it first moves
   the last position *forward* by `speed × age`. Why? (Hint: by the time a snapshot arrives,
   it's already slightly old.)
3. You close the browser tab for an hour. Is the turtle frozen during that hour? Where does
   your answer come from in the code?
4. You stop the server for 2 real hours, then start it. What day and time is it in his world?
   What does he "remember" about the gap? (Find `catch_up`.)
5. `_loop` clamps `dt` to at most 0.25 s. What would happen to the turtle after your laptop
   wakes from sleep if it didn't?
6. Why does the server check the `Origin` header on the WebSocket? What could a random website
   you visit do without that check?
7. The terrain formula exists twice: in Python and in TypeScript. Why not just once? What stops
   them from drifting apart?

---

## 3. Break it

Do these on a throwaway branch (see the guide's README). For each one: predict, run, compare.

**A. Make the browser dumb.** In `client/src/state/world.ts`, `interpolate`, change
`const k = 1 - Math.exp(-dt * 12)` to `const k = 1`. Reload the page and watch him walk.
*What changed, and why does the exponential smoothing fix it?*

**B. Starve the browser.** In `server/app/main.py`, `create_app`, change `tick_hz: float = 10.0`
to `2.0`. Restart the server. *Is the motion still smooth? Why does interpolation hide it, and
where does it start to break down?*

**C. Pull the plug.** With the page open, stop the server (Ctrl+C). Watch the HUD. Start it
again. *What does the page do on its own, and which lines do that?* Then check
`http://localhost:8000/api/events?limit=5` for the `woke_up` event.

**D. Break parity on purpose.** In `server/app/sim/terrain.py`, change `0.45` in `height_at` to
`0.5`. Run `cd server; .venv\Scripts\python -m pytest tests/test_parity.py -q`. *Which test fails
and what does its message tell you to do?* (Then undo it, and don't regenerate the file.)

**E. Be a hostile website.** With the server running:

```powershell
cd C:\Users\theed\projects\turtle-world\server
.venv\Scripts\python -m pytest tests/test_api.py -k origin -v
```

Read that test. *What exactly does it simulate, and what would happen without the check?*

---

## 4. Explain it back

In `docs/study/my-notes.md`, write one paragraph (5-8 sentences) answering:

> Why is the turtle's world simulated on the server instead of in the browser? What did that
> choice make possible later, and what did it cost?

Then ask Claude to review it honestly. A good paragraph names at least two things the choice
enabled and at least one real cost.

---

## 5. Interview drill

Answer out loud, under a minute each. Then read the notes below.

1. "Walk me through the architecture of this project."
2. "Why not just run the simulation in the browser? It would be simpler."
3. "How do you keep the animation smooth if the server only sends 10 updates a second?"
4. "What happens if the server crashes in the middle of something?"
5. "How do you make sure the Python and TypeScript versions of the same formula agree?"

<details>
<summary>What a strong answer covers (open only after answering)</summary>

1. **Architecture:** a FastAPI server owns the world and ticks it 10×/s; SQLite persists it;
   browsers connect over a WebSocket and render with React Three Fiber. One source of truth, many
   viewers. Later layers (inner life, AI brain) live on the server too.
2. **Why the server:** his life must continue with no tab open; state must survive restarts;
   the API key and spending limits must never reach the browser; the simulation must be testable
   in plain Python (weeks of life in seconds). **Cost:** two processes to run, network
   latency, and some formulas duplicated across languages.
3. **Smoothness:** extrapolate the last snapshot by its age (dead reckoning), then glide toward it
   with exponential smoothing; snap if the error gets large (after a reconnect). This is standard
   in multiplayer games.
4. **Crashes:** periodic saves every 5 s plus a save on shutdown; on startup `catch_up` advances
   the clock for the time away and logs a `woke_up` event. An interrupted walk resumes. Verified
   by an end-to-end test that hard-kills the server mid-walk.
5. **Parity:** a script generates sample outputs from Python into `shared/parity.json`. One test
   fails if the file is stale, and another fails if TypeScript disagrees by more than 1e-9 at 972
   points. Duplication is acceptable when a test makes drift impossible to miss.

</details>

---

## Your decisions in this module

Not everything here was Claude's idea. Know which calls were yours:

- You approved the milestone plan that put the server simulation (M2) *before* the AI brain,
  so the brain had a stable world to live in.
- You reviewed M2 by running it, restarting it, and confirming he kept living.

When you finish, say "Module 1 done" and paste your paragraph for review. Module 2 follows.
