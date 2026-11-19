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

## Client layout (M1)

- `client/src/sim/` — pure, tested logic: terrain height, clock/lighting, weather Markov chain,
  movement (`stepBody`), starter world generation, expressions. These are deliberately framework-free
  so they can be mirrored in Python when the server becomes authoritative.
- `client/src/state/world.ts` — zustand store. In M1 it runs the simulation; in M2 it mirrors the server.
- `client/src/turtle/Turtle.tsx` — procedural turtle. Reads the store each frame; swappable for a
  rigged GLB later.
- `client/src/world/` — terrain, pond, props, atmosphere (sky, sun/moon, fog, stars, clouds, rain),
  follow camera, simulation driver.
- `client/src/ui/HUD.tsx` — status, time and weather controls.

`WorldObject` (`sim/objects.ts`) is the shared shape for everything in the world. The starter meadow
uses it now; the server will persist it in M2, and the turtle's build tools will create it in M5.
