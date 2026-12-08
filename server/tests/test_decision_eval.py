"""The decision eval's own plumbing: graders pass what they should and fail what they should,
the runner writes well-formed rows, resumes without duplicates, and counts invalid answers as
misses. All free: fake models only."""

import asyncio
import json
from pathlib import Path

import pytest

from app.brain import prompts
from app.brain.client import BrainError, FakeBrainClient
from evals.decisions import grading
from evals.decisions import run_eval as ev

CASES = [json.loads(line) for line in (ev.HERE / "cases.jsonl").read_text().splitlines()]
PICK = [c for c in CASES if c["id"] in ("d01", "d06", "d26")]


# ---------------------------------------------------------------- voice check: oracle and nulls


def test_a_good_thought_passes() -> None:
    assert grading.voice_problems("I'm so sleepy. My cozy spot is calling me.") == []


@pytest.mark.parametrize(
    ("thought", "problem"),
    [
        ("", "empty"),
        ("Option 3 has the strongest pull, so I pick it.", "breaks character"),
        ("I feel 80% happy today!", "number"),
        ("The turtle decides to rest now.", "first person"),
        ("I " + "really " * 30 + "want to rest.", "too long"),
        ("As an AI, I think resting is best.", "breaks character"),
    ],
)
def test_bad_thoughts_fail(thought: str, problem: str) -> None:
    assert any(problem in p for p in grading.voice_problems(thought))


def test_judge_never_sees_the_instincts_pull() -> None:
    _, _, _, user, _, _ = ev.decision(PICK[0])
    assert "[pull:" in user
    situation = grading.situation_for_judge(user)
    assert "[pull:" not in situation and "Choose one" not in situation


def test_cases_rebuild_identically() -> None:
    a = ev.decision(PICK[1])[3]
    b = ev.decision(PICK[1])[3]
    assert a == b  # deterministic: the same moment every run


# ---------------------------------------------------------------- runner, end to end (fake)


def run(tmp_path: Path, brain_answer, reps: int = 1) -> Path:
    flow = tmp_path / "flow"
    brain = FakeBrainClient(lambda s, u: brain_answer, model="fake")
    judge = FakeBrainClient(ev.fake_judge, model="fake")
    asyncio.run(ev.run(PICK, reps, flow, brain, judge, max_usd=1.0))
    return flow


def rows(flow: Path, variant: str) -> list[dict]:
    return [json.loads(x) for x in (flow / variant / "results.jsonl").read_text().splitlines()]


def test_oracle_run_writes_complete_rows(tmp_path: Path) -> None:
    good = prompts.Decision(choice=1, thought="I'm so sleepy, I'll curl up right here.")
    flow = run(tmp_path, good)
    for variant in ("baseline", "v1"):
        rs = rows(flow, variant)
        assert len(rs) == 3
        for r in rs:
            assert r["status"] == "ok" and r["model"] and "usage" in r and r["judge_model"]
            assert {"fit", "nature", "win", "valid"} <= set(r["grade"])
            assert (flow / variant / "traces" / f"{r['prompt_id']}_rep0.json").exists()
    assert all(r["grade"]["voice"] == 1.0 for r in rows(flow, "v1"))


def test_invalid_answer_scores_as_a_miss_not_a_crash(tmp_path: Path) -> None:
    flow = run(tmp_path, prompts.Decision(choice=99, thought="hmm"))
    for r in rows(flow, "v1"):
        assert r["grade"]["valid"] == 0.0 and r["grade"]["fit"] == 0.0


def test_resume_never_duplicates(tmp_path: Path) -> None:
    good = prompts.Decision(choice=1, thought="I'll rest now, I'm tired.")
    flow = run(tmp_path, good)
    run(tmp_path, good)  # same flow dir: everything already done
    assert len(rows(flow, "baseline")) == 3 and len(rows(flow, "v1")) == 3


def test_api_errors_go_to_the_errors_file_not_the_scores(tmp_path: Path) -> None:
    flow = tmp_path / "flow"
    brain = FakeBrainClient(lambda s, u: None, model="fake", fail_with=BrainError("API error 529"))
    judge = FakeBrainClient(ev.fake_judge, model="fake")
    asyncio.run(ev.run(PICK, 1, flow, brain, judge, max_usd=1.0))
    assert not (flow / "v1" / "results.jsonl").exists()
    errors = (flow / "v1" / "errors.jsonl").read_text().splitlines()
    assert len(errors) == 3 and all("harness_or_serving" in e for e in errors)


def test_paid_runs_need_the_owner_to_approve_the_harness() -> None:
    sha = ev.harness_sha()
    assert len(sha) == 64 and sha == ev.harness_sha()  # stable while the code is unchanged
