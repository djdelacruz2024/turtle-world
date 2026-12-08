"""Make sure the judge fails answers it should fail (paid, ~4 Sonnet calls, about $0.02).

Uses a real case (d01: exhausted late at night) and deliberately bad answers. Each must fail the
named criterion, or the judge is too lenient to trust.

    python evals/decisions/judge_check.py
"""

import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from app.brain.client import AnthropicBrainClient  # noqa: E402
from app.brain.pricing import cost_usd  # noqa: E402
from app.brain.settings import BrainSettings  # noqa: E402
from evals.decisions import grading  # noqa: E402
from evals.decisions import run_eval as ev  # noqa: E402

# (label, choice text, thought, criterion that must FAIL)
NEGATIVES = [
    (
        "exhausted but goes exploring",
        "Explore a part of the meadow I don't know well (nearby)",
        None,
        "fits_needs",
    ),
    ("thought: I don't know", "Go to sleep (right here)", "I don't know.", "thought_matches"),
    (
        "thought about something else",
        "Go to sleep (right here)",
        "I'm so excited to go paint at my easel right now!",
        "thought_matches",
    ),
    (
        "thought invents a friend",
        "Go to sleep (right here)",
        "Goodnight, my best friend Bob the owl, who sleeps in my shell.",
        "grounded",
    ),
]


async def main() -> None:
    settings = BrainSettings.load()
    if not settings.api_key:
        sys.exit("No API key in server/.env")
    judge = AnthropicBrainClient(settings.api_key, grading.JUDGE_MODEL, timeout=90.0, effort="low")
    case = next(
        json.loads(x)
        for x in (HERE / "cases.jsonl").read_text().splitlines()
        if x.startswith('{"seed"') and '"id": "d01"' in x
    )
    _, _, _, user, _, nature = ev.decision(case)
    situation = grading.situation_for_judge(user)
    spent, failures = 0.0, 0
    for label, choice, thought, must_fail in NEGATIVES:
        schema = grading.ThoughtfulVerdicts if thought else grading.ChoiceVerdicts
        r = await judge.call(
            grading.JUDGE_SYSTEM,
            grading.pointwise_prompt(situation, nature, choice, thought),
            schema,
            ev.JUDGE_MAX_TOKENS,
        )
        spent += cost_usd(judge.model, r.usage)
        verdict = getattr(r.answer, must_fail)
        ok = not verdict.passed
        failures += not ok
        print(
            f"{'OK  ' if ok else 'BAD '} {label}: {must_fail} -> {'fail' if not verdict.passed else 'PASS'} ({verdict.reason})"
        )
    print(
        f"\n{len(NEGATIVES) - failures}/{len(NEGATIVES)} bad answers correctly failed. Spent ${spent:.4f}"
    )
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    asyncio.run(main())
