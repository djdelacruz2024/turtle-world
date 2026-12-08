v2: his body overrides the AI when he's exhausted, and his thoughts aim shorter.

## Why

From v1's failures:

- **Novelty over exhaustion (d02).** Energy very low at 23:23, and the AI chose stargazing in all
  three repeats ("I haven't watched the stars in a while"). A need that urgent shouldn't be up for
  debate.
- **Thoughts over the limit.** All 17 voice failures were thoughts slightly over 25 words.

## What changed

1. `app/inner/activities.py`: when he's exhausted (energy < 0.25 at night, or < 0.1 at any time),
   his only options are sleep and rest. This is a guardrail in code: the AI still chooses (sleep
   or rest), but it can't talk his body out of resting. It applies to his instincts too, and the
   wellbeing simulations still pass.
2. `app/brain/prompts.py`: his thought should be "about 12 to 20 words and never more than 25",
   leaving room under the hard limit (was "at most 25 words").

## Held constant

The judge, rubric, cases, and baseline are unchanged; v2 is compared head-to-head against the
frozen v1-era baseline choices. A known judge limitation (it doesn't see the world description,
so calling the rabbit "shy" is wrongly failed as ungrounded) affects v1 and v2 equally, so it is
left for a later re-baseline.

## Expected

Exhausted-at-night "fits needs" goes up to 100%, voice compliance goes up, and nothing else gets
worse. If other situations change beyond noise (about ±11 points), the prompt change had side
effects.
