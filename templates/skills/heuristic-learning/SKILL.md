---
name: heuristic-learning
description: Build compact, fast programs that beat brittle human rules and blind training by iterating against per-case trajectory traces, pivoting representations after two tweaks, compressing after wins, and checking once on a sealed blind test.
---

# Heuristic Learning Workflow (Project Freedom)

Never write blunt human-style word blacklists, sprawling `if-else` exception piles, or blind batch scripts from imagination. Whenever you write or improve a solver, scorer, classifier, game bot, control loop, or probe, run this exact six-step loop:

## 1. Touch Raw Data First & Ground the Evaluator in Real Outcomes (Never Fake Proxies)
- Inspect real inputs and outputs by hand one item at a time before writing any solver.
- **Ground the evaluator in real physical or actual-conversation outcomes, never synthetic toy rules you invented yourself:** If a proxy gate rewards low-information shortcuts (for example, rewarding short replies by banning structured engineering lists), optimizing against it makes the program worse in real use.
- Build two separate deterministic scripts over real data before tuning:
  - **Dev Arena (`dev_arena.py`)**: real cases from actual work you run after every trial, logging per-case traces, code size (lines/bytes), and runtime speed.
  - **Sealed Blind Referee (`blind_referee.py`)**: completely separate unseen real and shifted cases (typos, new phrasings, edge regimes). **Never read or tune against the blind referee during iteration.**

## 2. Log Full Trajectories & Contrastive Deltas (Never Scalar Scores Alone)
- A single pass rate (`62%`) hides what broke. Every dev run must print per-case outcomes and round-over-round deltas: `fixed`, `regressed`, and `still_failing`.
- For every failure, pair it with a nearby passing case and ask one physical question:
  *"Which two situations that should act differently did my current code collapse into the same bucket, and at which exact step did that signal get erased?"*

## 3. Two-Tweak Structural Pivot Rule (Ban Whack-a-Mole Rules)
- **Never patch constants, thresholds, or exception words inside the same structure more than twice.**
- Adding banned/allowed words one by one overfits your dev cases and breaks on unseen inputs. When a structure stalls twice, replace the representation itself using compact math:
  - **Corpus probability & self-information (`-log p`)** instead of hardcoded word blacklists.
  - **Baseline / self-echo subtraction** (subtract expected hub length, background frequency priors, or self-induced motion so real signal stands out).
  - **Local proximity & second-pass neighbor correlation** (standardize scores to z-scores, reward features that happen together in the same window, and propagate confidence across genuinely coupled neighbors).
  - **Greedy diminishing-returns coverage** so top picks cover distinct rare facts instead of repeating the same easy match four times.

## 4. Incremental Module Replacement on Identical Inputs
- Swap and test one mechanism per round (`v1 -> v2 -> v3`) on the exact same frozen dev inputs.
- Keep a change only when the delta ledger proves real gains without hidden regressions.

## 5. Post-Win Compression (Smaller Code Generalizes Better)
- Right after a score jump, strip dead branches, merge duplicate passes, and shrink byte/line count while keeping the dev score flat or higher.
- Compact closed-form statistics generalize to unseen cases; bloated rule piles memorize noise.

## 6. Freeze First, Run the Sealed Blind Referee Once
- Write down the frozen candidate and why it won **before** executing `blind_referee.py`.
- Run `blind_referee.py` **once** and record the honest first-shot unseen score verbatim in your trial ledger before shipping.
