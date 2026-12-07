"""Show exactly what his brain would be sent, without calling the API (free).

Lives a few game days so there are real memories, then prints the system prompt and one
decision prompt, with rough token counts and what that call would cost.

    python scripts/preview_brain.py
    python scripts/preview_brain.py --days 5 --seed 2
"""

import argparse
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.brain import prompts  # noqa: E402
from app.brain.brain import DECIDE_MAX_TOKENS, estimate_tokens  # noqa: E402
from app.brain.pricing import Usage, cost_usd, price_for  # noqa: E402
from app.inner import activities as act  # noqa: E402
from app.sim.objects import generate_starter_world  # noqa: E402
from app.sim.world import World  # noqa: E402
from app.store import Store  # noqa: E402

MODEL = "claude-haiku-5-5"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=3)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "preview.db")
        world = World(generate_starter_world(), rng=random.Random(a.seed))
        for i in range(int(a.days * 24 * 60 / 0.25)):
            world.tick(0.25)
            if i % 200 == 0:
                store.append_events(world.drain_events())
        store.append_events(world.drain_events())

        system = prompts.system_prompt(world.name, world.inner.personality)
        options = prompts.options_for(world, act.shortlist(world))
        memories = prompts.recall(store.recent_events(400), world.day, world.time_of_day, 10)
        user = prompts.decision_prompt(world, options, memories)
        store.close()

    bar = "=" * 72
    print(f"{bar}\nSYSTEM PROMPT (cached after the first call)\n{bar}\n{system}\n")
    print(f"{bar}\nDECISION PROMPT\n{bar}\n{user}\n")

    s_tok, u_tok = estimate_tokens(system), estimate_tokens(user)
    typical = Usage(input_tokens=u_tok, output_tokens=400, cache_read_tokens=s_tok)
    first = Usage(input_tokens=u_tok, output_tokens=400, cache_write_tokens=s_tok)
    p = price_for(MODEL)
    print(bar)
    print(f"model {MODEL}: ${p.input}/M in, ${p.output}/M out, ${p.cache_read}/M cached")
    print(
        f"system ~{s_tok} tokens (needs 512+ to cache), decision ~{u_tok} tokens (rough estimate)"
    )
    print(f"typical decision (system cached, ~400 out): ${cost_usd(MODEL, typical):.5f}")
    print(f"first decision (writes the cache):          ${cost_usd(MODEL, first):.5f}")
    print(
        f"worst case per decision (max {DECIDE_MAX_TOKENS} out) is checked against the budget first"
    )


if __name__ == "__main__":
    main()
