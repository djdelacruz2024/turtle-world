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

## Caveats

The judge is a model, calibrated with the owner's pilot review and a bad-answer check but not
against a large human-labeled set. The rubric deliberately weights company highly when he's
lonely (an owner decision). 15 of 40 cases are adjusted moments.

## Cost of this eval

Pilot $0.060 + judge checks $0.034 + full run $1.29 = **$1.38**.

## Reproduce

```powershell
cd server
.venv\Scripts\python evals\decisions\build_cases.py              # cases (free, deterministic)
.venv\Scripts\python evals\decisions\run_eval.py --fake          # plumbing check (free)
.venv\Scripts\python evals\decisions\judge_check.py              # judge sanity (~$0.02)
.venv\Scripts\python evals\decisions\run_eval.py --approve-harness --reps 3   # ~$1.30
```

Per-case results (grades and judge reasons) are in `.claude/hillclimb/decisions/*/results.jsonl`.
