"""Run the decision eval: his instincts (baseline) vs his AI brain (v1) on the same moments.

    python evals/decisions/run_eval.py --fake                    # free plumbing test
    python evals/decisions/run_eval.py --cases d01,d26 --reps 1  # paid pilot (cents)
    python evals/decisions/run_eval.py --reps 3                  # paid full run (~$1.50)

Paid runs read the API key from server/.env, the same place the brain reads it. They refuse to
start until the owner approves this exact eval code with --approve-harness, and they stop when
the eval's own spending cap (--max-usd) is reached.

Results go to .claude/hillclimb/decisions/<variant>/ in the eval-report format:
results.jsonl (one row per case and rep, written as it completes), traces/, errors.jsonl.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import random
import sys
import time
import zlib
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SERVER = HERE.parents[1]
REPO = SERVER.parent
sys.path.insert(0, str(SERVER))

from app.brain import prompts  # noqa: E402
from app.brain.brain import DECIDE_MAX_TOKENS  # noqa: E402
from app.brain.client import (  # noqa: E402
    AnthropicBrainClient,
    BrainClient,
    BrainError,
    FakeBrainClient,
)
from app.brain.pricing import Usage, cost_usd  # noqa: E402
from app.brain.settings import BrainSettings  # noqa: E402
from app.inner import activities as act  # noqa: E402
from evals.decisions import grading  # noqa: E402
from evals.decisions.build_cases import restore  # noqa: E402

BRAIN_MODEL = "claude-haiku-5-5"
CASE_TIMEOUT_S = 120.0
CONCURRENCY = 4
JUDGE_MAX_TOKENS = 2000
HARNESS_PATHS = [
    "server/evals/decisions/run_eval.py",
    "server/evals/decisions/grading.py",
    "server/evals/decisions/cases.jsonl",
    "server/app/brain/prompts.py",
    "server/app/inner/activities.py",
]

METRICS = [
    {"id": "fit", "label": "Fits needs", "kind": "binary"},
    {"id": "nature", "label": "Fits nature", "kind": "binary"},
    {"id": "win", "label": "Head-to-head", "kind": "float", "scale": 1},
    {"id": "valid", "label": "Valid choice", "kind": "binary"},
    {"id": "voice", "label": "Voice OK", "kind": "binary"},
    {"id": "grounded", "label": "Grounded", "kind": "binary"},
    {"id": "matches", "label": "Thought fits", "kind": "binary"},
]


# ---------------------------------------------------------------- bookkeeping


class Spend:
    """The eval's own spending cap, from real reported usage."""

    def __init__(self, cap: float) -> None:
        self.cap = cap
        self.total = 0.0

    def add(self, model: str, usage: Usage) -> None:
        if model in ("rule-based", "fake"):
            return
        self.total += cost_usd(model, usage)

    @property
    def exhausted(self) -> bool:
        return self.total >= self.cap


def usage_dict(u: Usage) -> dict[str, int]:
    return {
        "input_tokens": u.input_tokens,
        "output_tokens": u.output_tokens,
        "cache_read_input_tokens": u.cache_read_tokens,
        "cache_creation_input_tokens": u.cache_write_tokens,
    }


def harness_sha() -> str:
    h = hashlib.sha256()
    for rel in HARNESS_PATHS:
        h.update(rel.encode())
        h.update((REPO / rel).read_bytes())
    return h.hexdigest()


def done_keys(path: Path) -> set[tuple[str, int]]:
    if not path.exists():
        return set()
    return {(r["prompt_id"], r["rep"]) for r in map(json.loads, path.read_text().splitlines())}


def append(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


# ---------------------------------------------------------------- one decision


def decision(case: dict[str, Any]):
    """Rebuild the moment exactly as production would present it."""
    w = restore(case, rng_seed=zlib.crc32(case["id"].encode()))
    shortlist = act.shortlist(w)
    system, user, options = prompts.decision_request(w, shortlist, case["events"])
    nature = ", ".join(prompts.personality_words(w.inner.personality))
    return w, shortlist, system, user, options, nature


async def judge_call(judge: BrainClient, user: str, schema: type, spend: Spend):
    result = await judge.call(grading.JUDGE_SYSTEM, user, schema, JUDGE_MAX_TOKENS)
    if result.model and not result.model.startswith(judge.model):
        raise BrainError(f"judge served by {result.model}, expected {judge.model}")
    spend.add(judge.model, result.usage)
    if result.answer is None:
        raise BrainError(f"judge gave no verdict ({result.stop_reason})")
    return result


async def run_case(
    case: dict[str, Any],
    rep: int,
    variant: str,
    brain: BrainClient,
    judge: BrainClient,
    spend: Spend,
    baseline_choice: dict[tuple[str, int], str],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    w, shortlist, system, user, options, nature = decision(case)
    situation = grading.situation_for_judge(user)
    trace: list[dict[str, Any]] = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    row: dict[str, Any] = {
        "prompt_id": case["id"],
        "prompt": user,
        "tags": case["tags"],
        "rep": rep,
        "status": "ok",
    }
    grade: dict[str, float] = {}
    explanation: dict[str, str] = {}
    thought: str | None = None

    if variant == "baseline":
        picker = random.Random(zlib.crc32(case["id"].encode()) + rep)
        w.rng = picker
        chosen = act.pick(w, shortlist)
        index = shortlist.index(chosen)
        row.update(model="rule-based", usage=usage_dict(Usage()), stop_reason="end_turn")
        trace.append({"role": "assistant", "content": f"(instincts chose) {options[index].text}"})
        grade["valid"] = 1.0
    else:
        t0 = time.perf_counter()
        result = await brain.call(system, user, prompts.Decision, DECIDE_MAX_TOKENS)
        row["latency_s"] = round(time.perf_counter() - t0, 2)
        if result.model and not result.model.startswith(brain.model):
            raise BrainError(f"brain served by {result.model}, expected {brain.model}")
        spend.add(brain.model, result.usage)
        row.update(
            model=result.model or brain.model,
            usage=usage_dict(result.usage),
            stop_reason=result.stop_reason,
        )
        answer = result.answer
        if result.stop_reason == "max_tokens":
            row["status"] = "truncated"
        if answer is None or not 1 <= answer.choice <= len(options):
            # Production would fall back to instincts here; the eval counts it as a miss.
            trace.append(
                {
                    "role": "assistant",
                    "content": json.dumps(answer.model_dump() if answer else None),
                }
            )
            row["grade"] = {
                k: 0.0 for k in ("valid", "fit", "nature", "win", "voice", "grounded", "matches")
            }
            row["meta"] = {"refusal": result.stop_reason == "refusal"}
            return row, trace
        index = answer.choice - 1
        thought = prompts.clean_thought(answer.thought)
        trace.append(
            {
                "role": "assistant",
                "content": f"{answer.choice}. {options[index].text}\nthought: {thought}",
            }
        )
        grade["valid"] = 1.0
        problems = grading.voice_problems(thought)
        grade["voice"] = 0.0 if problems else 1.0
        if problems:
            explanation["voice"] = "; ".join(problems)

    choice_text = options[index].text
    row["meta"] = {
        "choice": index + 1,
        "choice_text": choice_text,
        "activity": shortlist[index].kind,
    }
    if thought is not None:
        row["meta"]["thought"] = thought

    # Pointwise judge: each criterion graded on its own.
    schema = grading.ThoughtfulVerdicts if thought else grading.ChoiceVerdicts
    jp = grading.pointwise_prompt(situation, nature, choice_text, thought)
    jr = await judge_call(judge, jp, schema, spend)
    v = jr.answer
    grade["fit"] = float(v.fits_needs.passed)
    grade["nature"] = float(v.fits_nature.passed)
    explanation["fit"], explanation["nature"] = v.fits_needs.reason, v.fits_nature.reason
    if thought:
        grade["grounded"] = float(v.grounded.passed)
        grade["matches"] = float(v.thought_matches.passed)
        explanation["grounded"], explanation["matches"] = (
            v.grounded.reason,
            v.thought_matches.reason,
        )
    judge_usage = jr.usage
    trace += [
        {"role": "tool_call", "name": "judge", "content": jp},
        {"role": "tool_result", "content": json.dumps(v.model_dump(), indent=2)},
    ]

    # Head-to-head against the instincts' choice for the same case and rep.
    if variant == "baseline":
        baseline_choice[(case["id"], rep)] = choice_text
        grade["win"] = 0.5  # neutral on the reference variant
    else:
        other = baseline_choice.get((case["id"], rep))
        if other is None:
            raise BrainError("no baseline choice for this case/rep: run baseline first")
        if other == choice_text:
            grade["win"] = 0.5
            explanation["win"] = "same choice as instincts"
        else:
            flip = random.Random(zlib.crc32(case["id"].encode()) * 31 + rep).random() < 0.5
            a, b = (other, choice_text) if flip else (choice_text, other)
            pp = grading.pairwise_prompt(situation, nature, a, b)
            pr = await judge_call(judge, pp, grading.Pairwise, spend)
            winner = pr.answer.winner.strip().upper()
            ours = "B" if flip else "A"
            grade["win"] = 1.0 if winner == ours else 0.0 if winner in ("A", "B") else 0.5
            explanation["win"] = f"{pr.answer.winner}: {pr.answer.reason}"
            judge_usage = Usage(
                judge_usage.input_tokens + pr.usage.input_tokens,
                judge_usage.output_tokens + pr.usage.output_tokens,
                judge_usage.cache_read_tokens + pr.usage.cache_read_tokens,
                judge_usage.cache_write_tokens + pr.usage.cache_write_tokens,
            )
            trace += [
                {"role": "tool_call", "name": "pairwise_judge", "content": pp},
                {"role": "tool_result", "content": json.dumps(pr.answer.model_dump(), indent=2)},
            ]

    row.update(
        grade=grade,
        explanation=explanation,
        judge_model=judge.model,
        judge_usage=usage_dict(judge_usage),
    )
    return row, trace


# ---------------------------------------------------------------- the run


async def run(
    cases: list[dict[str, Any]],
    reps: int,
    flow: Path,
    brain: BrainClient,
    judge: BrainClient,
    max_usd: float,
    variants: tuple[str, ...] = ("baseline", "v1"),
) -> Spend:
    """Run the variants in order. A later AI variant (v2, v3, ...) is compared head-to-head with
    the frozen baseline results already on disk, never a regenerated baseline."""
    spend = Spend(max_usd)
    baseline_choice: dict[tuple[str, int], str] = {}
    sem = asyncio.Semaphore(CONCURRENCY)

    # Rebuild baseline choices already on disk (resume), so v1 can compare against them.
    bl = flow / "baseline" / "results.jsonl"
    if bl.exists():
        for r in map(json.loads, bl.read_text().splitlines()):
            if "meta" in r and "choice_text" in r["meta"]:
                baseline_choice[(r["prompt_id"], r["rep"])] = r["meta"]["choice_text"]

    for variant in variants:
        out = flow / variant
        done = done_keys(out / "results.jsonl")
        todo = [(c, r) for c in cases for r in range(reps) if (c["id"], r) not in done]

        async def one(
            case: dict[str, Any], rep: int, variant: str = variant, out: Path = out
        ) -> None:
            async with sem:
                if spend.exhausted:
                    return
                try:
                    row, trace = await asyncio.wait_for(
                        run_case(case, rep, variant, brain, judge, spend, baseline_choice),
                        CASE_TIMEOUT_S,
                    )
                except TimeoutError:
                    append(
                        out / "errors.jsonl",
                        {"prompt_id": case["id"], "rep": rep, "class": "timeout"},
                    )
                    return
                except BrainError as e:
                    append(
                        out / "errors.jsonl",
                        {
                            "prompt_id": case["id"],
                            "rep": rep,
                            "class": "harness_or_serving",
                            "error": str(e),
                        },
                    )
                    return
                append(out / "results.jsonl", row)
                trace_path = out / "traces" / f"{case['id']}_rep{rep}.json"
                trace_path.parent.mkdir(parents=True, exist_ok=True)
                trace_path.write_text(json.dumps(trace, indent=1), encoding="utf-8")

        await asyncio.gather(*(one(c, r) for c, r in todo))
    return spend


def summarize(flow: Path) -> str:
    lines = []
    found = sorted(
        (p.name for p in flow.iterdir() if (p / "results.jsonl").exists()),
        key=lambda n: (n != "baseline", n),
    )
    for variant in found:
        path = flow / variant / "results.jsonl"
        if not path.exists():
            continue
        rows = [r for r in map(json.loads, path.read_text().splitlines()) if r["status"] == "ok"]
        errs = flow / variant / "errors.jsonl"
        n_err = len(errs.read_text().splitlines()) if errs.exists() else 0
        name = "instincts" if variant == "baseline" else f"AI brain, {variant}"
        lines.append(f"\n{variant} ({name}): {len(rows)} graded, {n_err} errors")
        for m in METRICS:
            vals = [r["grade"][m["id"]] for r in rows if m["id"] in r.get("grade", {})]
            if not vals:
                continue
            mean = sum(vals) / len(vals)
            half = 1.96 * math.sqrt(max(mean * (1 - mean), 1e-9) / len(vals))
            lines.append(f"  {m['label']:<14} {mean:6.1%} +/-{half:.1%}  (n={len(vals)})")
        by_tag: dict[str, list[float]] = {}
        for r in rows:
            by_tag.setdefault(r["tags"][0], []).append(r["grade"].get("fit", 0))
        lines.append(
            "  fits needs by situation: "
            + ", ".join(f"{t} {sum(v) / len(v):.0%}" for t, v in sorted(by_tag.items()))
        )
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument(
        "--variant",
        default="v1",
        help="AI variant to run: v1 also runs the baseline; v2+ reuse the frozen baseline",
    )
    ap.add_argument("--cases", help="comma-separated case ids (default: all)")
    ap.add_argument(
        "--max-usd", type=float, default=2.50, help="stop when the eval has spent this much"
    )
    ap.add_argument("--fake", action="store_true", help="free plumbing test with fake models")
    ap.add_argument(
        "--flow",
        default="decisions",
        help="results folder under .claude/hillclimb/ (e.g. a focused subset)",
    )
    ap.add_argument("--approve-harness", action="store_true", help="owner approves this eval code")
    a = ap.parse_args()

    cases = [json.loads(line) for line in (HERE / "cases.jsonl").read_text().splitlines()]
    if a.cases:
        wanted = set(a.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]

    if a.fake:
        flow = REPO / ".claude" / "hillclimb" / "decisions-fake"
        brain = FakeBrainClient(
            lambda s, u: prompts.Decision(choice=1, thought="I feel sleepy, so I'll rest."),
            model="fake",
        )
        judge = FakeBrainClient(fake_judge, model="fake")
    else:
        flow = REPO / ".claude" / "hillclimb" / a.flow
        state_path = flow / "_state.json"
        sha = harness_sha()
        state = json.loads(state_path.read_text()) if state_path.exists() else {}
        if a.approve_harness:
            state = {"metrics": METRICS, "harness_paths": HARNESS_PATHS, "harness_sha": sha}
            flow.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps(state, indent=2))
        elif state.get("harness_sha") != sha:
            print(
                "The eval code changed (or was never approved). Read it, then rerun with --approve-harness."
            )
            sys.exit(2)
        settings = BrainSettings.load()
        if not settings.api_key:
            print("No API key in server/.env: add one to run the paid eval (or use --fake).")
            sys.exit(2)
        brain = AnthropicBrainClient(settings.api_key, BRAIN_MODEL, effort="low")
        judge = AnthropicBrainClient(
            settings.api_key, grading.JUDGE_MODEL, timeout=90.0, effort="low"
        )

    print(
        f"{len(cases)} cases x {a.reps} reps, {'FAKE' if a.fake else 'PAID'}, cap ${a.max_usd:.2f}"
    )
    t0 = time.perf_counter()
    variants = ("baseline", "v1") if a.variant == "v1" else (a.variant,)
    if a.variant != "v1" and not (flow / "baseline" / "results.jsonl").exists():
        sys.exit("Run the baseline first: a later variant is compared against its frozen results.")
    spend = asyncio.run(run(cases, a.reps, flow, brain, judge, a.max_usd, variants))
    print(
        f"done in {time.perf_counter() - t0:.0f}s, spent ${spend.total:.4f}"
        + (" (CAP REACHED)" if spend.exhausted else "")
    )
    print(summarize(flow))


def fake_judge(schema: type, user: str) -> Any:
    v = grading.Verdict(passed=True, reason="fake")
    if schema is grading.Pairwise:
        return grading.Pairwise(winner="tie", reason="fake")
    if schema is grading.ThoughtfulVerdicts:
        return grading.ThoughtfulVerdicts(
            fits_needs=v, fits_nature=v, grounded=v, thought_matches=v
        )
    return grading.ChoiceVerdicts(fits_needs=v, fits_nature=v)


if __name__ == "__main__":
    main()
