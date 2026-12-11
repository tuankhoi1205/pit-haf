# Final pipeline v1.0 — data card (validation runs)

Runs of all eight final arms (Q3, L0, L1, D2, L2, HAF, A5, A7) on the validation split
(decisions 2024-07 … 2024-12), with prompt set `final_prompts_v1.4`, frozen at commit
`f08ce048f0905b084c3a44b53bb50c31f1f47038` before the first validation run. Every model request
and raw response is stored under `outputs/final-runs/<run>/calls/`. The test lock
`configs/final_test_lock.json` was written on 2026-12-11 from exactly these six runs, so the
prompts, rules and thresholds below are fixed for the test split.

| Run | Month | Samples | Model calls |
|---|---|---:|---:|
| `20261207T144814Z-19aa0372` | 2024-07 | 13 | 163 |
| `20261207T155125Z-73547e89` | 2024-08 | 13 | 161 |
| `20261208T020018Z-7ce0bffb` | 2024-09 | 12 | 152 |
| `20261208T025929Z-3a36d038` | 2024-10 | 13 | 161 |
| `20261208T040415Z-a8304c08` | 2024-11 | 12 | 146 |
| `20261208T045552Z-8e17e0f9` | 2024-12 | 13 | 164 |

The six runs share one plan, prompt set and code hashes. Together they cover all 76 labelled
validation samples exactly once. The other two samples have an ex-rights date inside the label
window. Each run was replayed without model calls right after it finished, at `replay_commit`.
All 947 calls match their schema, and none failed.

Runtime: Ollama 0.40.21 for every run, recorded in `model/version.response.raw`. The
development runs and the prompt pilots ran on 0.40.19. Replaying three stored pilot requests on
0.40.21 gave different text, with the same directions. The test split must run on 0.40.21 too.
The model tag `qwen3:4b` is Qwen3-4B-Thinking-2507 (Q4_K_M, digest `359d7dd4…`). It runs with
`think: false` under a JSON-schema grammar, and no call produced a reasoning field.

`manifest.json` pins each run's seal, plan, prompt and code hashes, and the validation
evaluation `outputs/final-evaluations-v11/20261211T065403Z-4d1970b8` (evaluation config v1.2,
6 month blocks). That evaluation selects the thresholds carried to the test split:
- abstention threshold 0 for every LLM arm, which adds no abstention;
- Q4 probability threshold 0.657.

Known behaviour: the LLM arms answer UP on 60–75 of 76 samples (L0 abstains on all), while 59 of
76 labels are DOWN. Their Macro-F1 is 0.18–0.28, against 0.50 for Q3 and 0.43 for Q4.
Confidence does not separate right from wrong (ECE about 0.5).

One call in the 2024-08 run ran through a machine sleep of about nine hours. The evaluation's
latency rule excludes it. It is a single call, shared by HAF and A7 on the same sample.

These are validation numbers used to select thresholds, not results. Model responses and
evidence texts are not redistributed.
