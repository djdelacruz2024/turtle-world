# Turtle World: architecture study guide

This project was built with an AI coding tool (Claude Code). I directed it: the vision, the
design principles, and the calls on what to build and what to cut. Claude wrote the code. This
guide is how I make sure I own the **architecture**: I can explain every major decision, its
tradeoffs, and the evidence behind it, and I can defend it in an interview.

Coding is cheap now. Knowing what to build, and why, is the job.

## How each module works

| Step | What you do |
|---|---|
| **Read** | The 2-3 files that matter, with a map of where to look. Skim the rest. |
| **Predict** | Answer the questions *before* running anything. Write your guesses down. |
| **Break it** | Change one thing, run it, and see whether your prediction held. |
| **Explain it back** | Write a short paragraph in your own words in `my-notes.md`. Then ask for an honest review. |
| **Interview drill** | Answer the questions out loud, in under a minute each. |

Rule: don't look at the "what a strong answer covers" notes until you've written your own answer.

## Modules

1. [The world lives on the server](01-the-world-lives-on-the-server.md)
2. Emotions in three layers, and "the same thing gets old" *(coming next)*
3. Testing feelings with simulation *(coming)*
4. Design principles as constraints: "not a pet" *(coming)*
5. The AI chooses, code feels *(coming)*
6. Prompts, caching, and evaluating the brain *(coming)*
7. Interview drills: pitch, tradeoffs, bugs *(coming)*

## Setup for the "break it" experiments

```powershell
cd C:\Users\theed\projects\turtle-world
git switch -c study/module-1     # experiment on a branch you can throw away
# ...break things...
git switch m3b-brain             # come back; delete the study branch when done
git branch -D study/module-1
```
