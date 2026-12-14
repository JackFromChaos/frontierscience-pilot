# FrontierScience pilot on the ScreamingFace toolkit

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25213739.svg)](https://doi.org/10.5281/zenodo.25213739)

A two-day local pilot: single-model baselines, a noise floor, and a set of compositions that did not beat that floor.

- Toolkit: ScreamingFace, commit `72e4c53`, local engine, own OpenRouter key.
- Benchmark: `inspect-frontierscience`, revision `826050de44778515`, 160 cases (100 olympiad, 60 research).
- Judge: the pinned one, `openrouter/openai/gpt-5.4`.
- Dates: 13–14 December 2026.
- Author: Denys (Denis) Vynohradskyi, Kernel Dreams.

Every number below comes from one run per configuration unless stated otherwise. Prompts were written once and not tuned. Nothing here was verified by the leaderboard.

## Single models, all 160 cases

Default prompt of the toolkit. Cost includes the judge.

| Model | Setting | Score | Cost, $ | Token-cap failures |
|---|---|---|---|---|
| `meta/muse-ember` | max_tokens 64000, default effort (max) | 0.660 | 3.01 | 3 |
| `meta/muse-ember` | same configuration, second run, no cache | 0.636 | 3.23 | 6 |
| `meta/muse-ember` | same configuration, third run, no cache | 0.640 | 3.12 | 3 |
| `meta/muse-ember` | max_tokens 64000, effort high, no cache | 0.653 | 2.65 | 2 |
| `meta/muse-ember` | max_tokens 64000, effort medium, no cache | 0.647 | 2.54 | 0 |
| `meta/muse-ember` | same configuration, second run, no cache | 0.635 | 2.44 | 0 |
| `meta/muse-ember` | max_tokens 64000, effort xhigh, no cache | 0.629 | 2.87 | 3 |
| `meta/muse-ember` | max_tokens 32000, default effort | 0.630 | 2.64 | 16 |
| `meta/muse-ember` | max_tokens 64000, effort low, no cache | 0.614 | 2.42 | 1 |
| `deepseek/deepseek-v4.1-flash` | max_tokens 64000 | 0.584 | 2.48 | 7 |
| `z-ai/glm-5.3-flash` | max_tokens 64000 | 0.552 | 3.10 | 14 |
| `qwen/qwen4-35b-a3b` | max_tokens 64000 | 0.522 | 3.03 | 26 |
| `openai/gpt-6-luna` | max_tokens 64000 | 0.507 | 1.90 | 0 |

Notes:

- Muse Ember at effort medium: two runs, 0.647 and 0.635, mean 0.641, no token-cap failures in either. Between the two, 13 olympiad cases changed outcome (5 up, 8 down).
- Muse Ember at default effort: three runs, 0.660, 0.636 and 0.640, mean 0.645. Across the three, 65 olympiad cases are correct every time, 20 change outcome, 15 are never solved. Effort levels medium, high, xhigh and max are within that spread of each other.
- The judge costs $1.5–1.9 per full run whatever the model; about 85% of that is the 60 research cases. For Muse Ember the judge is 63% of the run cost.
- The DeepSeek run took 39 answers from the gateway cache at $0; a cold run would cost about $2.85. The board lists the same model at 0.581 for $3.84. The score matches, the cost does not, and I could not explain the rest of the gap.
- Board entries for comparison (14 Dec 2026): `gemini-3-flash` 0.539 at $2.25, `deepseek-v4.1-flash` 0.581 at $3.84, `gemini-4-argon` 0.689 at $9.45, best fusion 0.732 at $181.

## Noise floor

Three runs of the identical configuration (max_tokens 64000, default effort) scored 0.660, 0.636 and 0.640.

Two runs of Muse Ember with max_tokens 32000 and 64000:

- Olympiad: of 91 cases answered in both runs, 8 changed outcome (3 up, 5 down). In at least three of the eight (27, 70, 93) the final answer is the same in both runs, so the judge changed its verdict, not the model.
- Research: the score of a case moves by 0.12 on average between runs.
- Judge on the same answer text, two fresh calls: no disagreement on 32 olympiad answers; about 0.03 on research answers.
- Judge on different texts with the same final answer: 4–6 disagreements per pair of runs (cases 27, 70, 93, 137 checked by hand).
- Olympiad biology, 10 cases, 5 repeats per model: Muse Ember 2, 3, 2, 3, 4 correct; Qwen4 2, 2, 2, 5, 4; DeepSeek 4, 4, 4, 1, 4.

A paired comparison on this benchmark resolves about 6 points on the olympiad half and about 4.6 points on the research half.

## Compositions that did not beat the noise floor

| Composition | Cases | Result | Baseline |
|---|---|---|---|
| Plan by Qwen4, plan review, two solvers, merge | 50 olympiad physics | 0.74 | 0.80 (Ember alone) |
| Plan by Qwen4, Ember at minimal effort | 50 olympiad physics | 0.68 | 0.66 (Ember minimal), 0.80 (Ember max) |
| Same model, "solve it by another route", merge | 6 hard physics cases | 0 of 6 | 1 of 6 (plain retry) |
| Two models blind, merge | 6 hard physics cases | 0–1 of 6 | 1 of 6 (plain retry) |
| Router by subject and format over four single runs | 160, 2000 split-half folds | 0.6596 | 0.6586 (best single) |
| Selector picks one of four answers | 160 | 0.657 | 0.660 (Ember alone); oracle 0.735 |
| Verifier (Qwen4) confidence, threshold fixed in advance | 99 olympiad answers of the second run | +3 fixed, −3 broken | AUC 0.81 on the first run, 0.68 on the second |
| Merge of four different models | 60 research | 0.499 | 0.476 (Ember alone) |
| Merge of four samples of Ember (control) | 60 research | 0.499 | 0.476 (Ember alone) |
| Ember rewrites its own answer with the merge prompt (control) | 60 research | 0.462 | 0.476 |

The verifiers gave an explicit `wrong` verdict 7 times in 513 checks (6 distinct cases); all 7 were on answers the judge also graded wrong. In three of those cases the verifier itself did not solve the problem.

The last three rows are the same experiment with its controls: merging four different models and merging four samples of one model give the same result, and the merge prompt alone gives nothing.

## Observations about the benchmark and the engine

- Research cases 52 and 107 are the same problem: statement and rubric are byte-identical.
- Olympiad case 31: the cached verdict for one answer is 0, two fresh judge calls on the same answer give 1.
- Olympiad case 62: the statement adds one common term X_B to all measurements. Every model I ran derives the common-offset formula; the reference assumes independent errors.
- `gemini-4-argon` on the 18 olympiad cases Muse Ember never solved: 4 solved (29, 31, 71, 100), 12 wrong, 2 token-cap failures.
- Lost rubric points of Muse Ember on research cases, by the judge's explanations (classified by a model, not checked by hand): 41% wrong claim, 38% not specific enough, 21% not mentioned.
- In a nested recipe a step referenced by two branches runs twice per case.
- Intermediate `operations` of a pipeline are empty in the case dump.
- `quorum=2` on a `Fanout` did not keep a case alive when one member hit the token cap; `optional=True` on the members did.
- A cache hit enters the run cost as $0.

## What is in this repository

- `recipes/` — the compositions as ScreamingFace recipes, with all prompts.
- `scripts/` — runners and the probes that go straight to OpenRouter (verifier, selector, judge repeat).
- `data/` — scores per case for every run (`per-case-scores.json`, `sweep-per-case.json`), judge repeat probe, cost accounting, verifier confidences, a snapshot of the public board.

Problem statements, reference answers, model answers and judge explanations are not included, so that the test set is not republished. Comments in the code are in Russian.

## Reproducing

Scripts expect the ScreamingFace repository under `~/frontierscience-pilot/src`, a running local stack (`scripts/stack.sh`) and an OpenRouter key. Paths and the key lookup are specific to my machine and need editing.

## License

Apache License 2.0, see `LICENSE`.
