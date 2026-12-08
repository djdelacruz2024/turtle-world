# Decision eval: does his AI brain choose better than his instincts?

**Question.** When the turtle is about to choose what to do next, does Claude Haiku 5.5 (his AI
brain) pick something that better fits his feelings, needs, and nature than his rule-based
instincts do, given the same six options?

## Setup

- **Cases:** 40 decision moments captured from eight simulated 14-day lives, 5 per situation:
  exhausted at night, storm, sad, lonely, bored, friend nearby, happy, ordinary. 25 are real
  moments; 15 are real moments adjusted to create situations that are rare by design (exhaustion,
  sadness, boredom), tagged `adjusted`. Cases were reviewed and approved before any paid run.
- **Systems:** `baseline` = his instincts (utility score + softmax), `v1` = the AI brain, both
  choosing from the same shortlist built by the production code path (`prompts.decision_request`).
- **Grading:** a Claude Sonnet 5.5 judge (a different model from the one tested), with atomic
  pass/fail criteria, each with a one-line reason: *fits needs*, *fits nature*, and for the AI's
  thought, *grounded* (mentions only what's in the situation) and *thought fits* (connects to the
  chosen activity). Plus a blind head-to-head (randomized order, identical choices tie for free;
  the judge never sees the instincts' pull labels) and free programmatic voice checks.
- **Validation before the paid run:** a 5-case pilot reviewed by the owner (grading sign-off),
  and a judge check on deliberately bad answers. That check caught the judge passing
  "I don't know." as a matching thought, and the rubric was tightened (4/4 now fail).
- **Run:** 40 cases × 3 repeats × 2 systems = 240 graded decisions, 0 errors, 0 truncations.
  Error bars are 95% intervals clustered by case (repeats of one case aren't independent).

## Results (v1, 2026-12-08)

| Metric | Instincts | AI brain |
|---|---|---|
| Choice fits his feelings and needs | 62.5% ± 12.9 | **81.7% ± 11.4** |
| Paired difference (AI − instincts) | | **+19.2 points ± 14.0** |
| Choice fits his nature | 82.5% ± 10.7 | **97.5% ± 3.6** |
| Head-to-head when choices differed (79 of 120) | won 15 | **won 64 (81%)** |
| Thought is grounded | – | 94.2% ± 4.0 |
| Thought fits the choice | – | 100% |
| Thought follows the voice rules | – | 85.8% ± 7.0 (all failures: over 25 words) |
| Cost per decision (Haiku 5.5, prompt cached) | free | **$0.00015** |
| Latency per decision | – | 1.7 s median, 4.3 s max |

Fits needs, by situation (5 cases × 3 repeats each):

| Situation | Instincts | AI brain |
|---|---|---|
| exhausted at night | 100% | 80% |
| storm | 7% | 93% |
| sad | 60% | 100% |
| lonely | 40% | 73% |
| bored | 67% | 100% |
| friend nearby | 73% | 67% |
| happy | 100% | 100% |
| ordinary | 53% | 40% |

## What the failures show

- **Where the AI wins: loneliness and sadness.** It seeks out friends and comfort where the
  instincts drift to solitary activities. The storm cases were also lonely moments with the frog
  available; the instincts danced in the rain alone, while the AI went to sit with the frog.
- **Its one real weakness: novelty over exhaustion.** In one case (d02, energy very low at 23:23)
  it chose stargazing in all three repeats ("I haven't watched the stars in a while"). The
  "haven't done it in a while" note outweighed his body's need for sleep.
- **Curiosity over company.** In some "ordinary" and "friend nearby" moments it explores when he's
  quite lonely and a friend is near. The owner-approved rubric counts that as a miss.
- **Judge limitation.** 2 of the 7 "grounded" failures are judge errors: the AI called the rabbit
  "shy", which is in the brain's world description but not in what the judge sees. The grounded
  score is slightly understated.

## v2: fix the weaknesses, then measure (2026-12-08)

Changes (see `.claude/hillclimb/decisions/v2/change.md`): when he's exhausted, his options narrow
to sleep or rest (a guardrail in code); his thought aims for 12-20 words. Judge, rubric, cases,
and the frozen baseline were unchanged, so v1 and v2 are directly comparable. Prediction written
before the run: exhaustion to 100%, voice up, nothing else moving beyond noise.

| Metric | Instincts | v1 | v2 |
|---|---|---|---|
| Choice fits his feelings and needs | 62.5% | 81.7% | **85.8%** (v2 − v1: +4.2 ± 10.0, not significant) |
| Choice fits his nature | 82.5% | 97.5% | 94.2% |
| Thought follows the voice rules | – | 85.8% | **98.3%** (+12.5 ± 7.3, significant) |
| Thought is grounded | – | 94.2% | 91.7% |
| Head-to-head when choices differed | – | 64 vs 15 | 61 vs 12 |
| Exhausted at night: fits needs | 100% | 80% | **100%** |
| Sad: fits needs | 60% | 100% | **60%** ⚠ |
| Median thought length (words) | – | 22 | 19 |

**What worked.** Exhaustion is fixed, and guaranteed by code rather than hoped for from the
prompt. Voice compliance rose 12.5 points; median thought length fell from 22 to 19 words.

**What didn't go as predicted: sadness during storms.** The drop is two cases (d11, d14): he's
sad, it's storming, and he's easily rattled by storms. v1 painted at the cozy easel (5 of 6
times); v2 mostly danced in the rain or explored, both tagged "haven't done it in a while". It is
only five cases, so it may be noise, but it's the same pattern as v1's exhaustion failure:
**the novelty note pulls the AI toward fresh things over what he needs.** The v2 guardrail
fixed one symptom (exhaustion); the root cause, how strongly novelty is presented, remains. The
small prompt edit may also have shifted choices: LLM behavior is sensitive to wording, which is
why every change is measured.

**Decision.** Keep v2: the exhaustion guardrail is enforced by code, and the voice gain is
significant. Next, confirm the sad-in-storm effect with more repeats on just those cases before
changing anything (cheap), then address the root cause: how novelty is presented to the brain.

## Confirming, then v3: a rejected hypothesis and a grading flaw (2026-12-08)

**Confirmation.** The sad and storm cases (d06-d15) rerun at 5 repeats with v2 (reps 0-2 reused,
3-4 new; `.claude/hillclimb/sad-storm/`). The drop was real at that grain: in d11 and d14 (sad
during a storm, easily rattled by storms) v2 fit his needs 1 of 5 times each, mostly choosing to
dance in the rain. The other 8 cases were solid (storm overall: instincts 16%, v2 96%).

**v3 hypothesis: novelty was counted twice.** Each option's pull already includes freshness, and
the text added "(haven't done it in a while)" on top. v3 removed that note, one change only.

**Result: rejected.** On the same 10 cases × 5 repeats, v3 = v2: fits needs 82.0% vs 82.0%
(paired 0.0 ± 5.8), and d11/d14 still danced in the rain 9 of 10 times. The note was not the
cause. v3 was **reverted**: no measured benefit, and its side-effect check (all 40 cases) was
skipped to save budget, so there was no case for shipping it.

**What v3 uncovered instead: the judge grades the same choice differently.** In d14 the
instincts *also* chose "Dance in the rain" in all 5 repeats, and the judge passed it 5/5. When
the AI made the identical choice, the judge failed it 5/5. The difference is the AI's thought
("The storm frightens me a little, but..."): the judge grades the choice and the thought in one
call, so the thought colors the verdict on the choice. The instincts have no thought, so the
judge only sees "quite calm" and passes. **The choice criteria and the thought criteria must be
graded in separate calls**, as the eval guide recommends; they were combined here to save cost.

**What this means for the numbers above.** Choice-level scores (fits needs, fits nature) for the
AI are biased by its own thoughts. Mostly that cuts against the AI: a thought that admits fear
turns a choice the judge would otherwise pass into a fail. The d11/d14 "regression" is partly
this artifact (plus the AI writing a frightened thought while the situation says "quite calm").
The direction and size of the bias on the full 40 cases are not yet measured.

**The fix** (not yet run): grade each choice once per unique (case, choice), without any
thought, so identical choices get identical grades by construction; grade thoughts in a separate
call. Existing decisions can be re-graded without new brain calls (judge-only, about $0.50).

## Caveats

The judge is a model, calibrated with the owner's pilot review and a bad-answer check but not
against a large human-labeled set. The rubric deliberately weights company highly when he's
lonely (an owner decision). 15 of 40 cases are adjusted moments.

## Cost of this eval

Pilot $0.060 + judge checks $0.034 + v1 run $1.29 = $1.38. v2 run $0.86. Confirmation $0.23. v3 $0.41. **Total $2.88.**

## Reproduce

```powershell
cd server
.venv\Scripts\python evals\decisions\build_cases.py              # cases (free, deterministic)
.venv\Scripts\python evals\decisions\run_eval.py --fake          # plumbing check (free)
.venv\Scripts\python evals\decisions\judge_check.py              # judge sanity (~$0.02)
.venv\Scripts\python evals\decisions\run_eval.py --approve-harness --reps 3   # ~$1.30
```

Per-case results (grades and judge reasons) are in `.claude/hillclimb/decisions/*/results.jsonl`.
