v3: stop telling the brain about novelty twice ("haven't done it in a while" removed from options).

## Why

Both failures the eval found follow one pattern: the brain picked whatever was marked
"haven't done it in a while" over what he needed.

- v1, d02: exhausted at 23:23, chose stargazing ("I haven't watched the stars in a while").
- v2, d11 and d14: sad during a storm and easily rattled by storms, chose to dance in the rain
  (marked "haven't done it in a while"). Confirmed with 5 repeats: 1 of 5 fits needs in each,
  versus 5 of 6 for v1.

Novelty is already part of each option's "pull" (the instincts' utility includes how fresh it
feels). Adding it again in words double-counts it.

## What changed

`app/brain/prompts.py`, `options_for`: the freshness note is removed. Each option now shows
only what it is, how far, and its pull. One change, so any effect is attributable to it.

## Held constant

Judge, rubric, cases, the frozen baseline, the exhaustion guardrail and the thought-length line
(both from v2).

## Expected

d11 and d14 (sad in a storm) recover toward v1's level; other situations don't get worse
beyond noise. Risk: with novelty mentioned less, he might repeat favorite activities more.
