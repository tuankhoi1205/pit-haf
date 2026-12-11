# Final pipeline v1.0 — data card (development runs only)

Runs of the final arms (Q3, L0, L1, D2, L2, HAF, A5, A7) through the temporal gate, with every
model request and raw response stored under `outputs/final-runs/<run>/calls/`. The validation
runs with the frozen prompts v1.4 are described in `data/validation/final-pipeline-v1.0/`. No
test run exists; `configs/final_test_lock.json` does not exist, so the test split is refused.

| Run | Prompts | Samples | Status |
|---|---|---:|---|
| `20261128T103057Z-07c56ed2` | v1.0 | 3 (2023-07) | smoke; one synthesis hit the 512-token limit |
| `20261128T104815Z-f1e3833b` | v1.1 | 5 of 13 (2023-07) | interrupted when the session ended; sealed with `INTERRUPTED.json`, never evaluated |
| `20261129T024749Z-36201670` | v1.2 | 12 (2023-07) | complete; replayed without model calls |
| 11 runs `20261130T013733Z-90a7342f` … `20261130T094146Z-32094f72` | v1.2 | 142 (2023-08 … 2024-06, one run per month) | complete; each replayed right after it finished |
| `20261201T021530Z-6e9ca82b`, `20261201T030459Z-c149688b`, `20261201T035653Z-592afcbd` | v1.3 | 39 (2023-09, 2024-01, 2024-05) | pilot of arms Q3, L0, L1, D2, L2, HAF; each replayed right after it finished |
| `20261201T064130Z-c045905e`, `20261201T073307Z-63781f8f`, `20261201T082930Z-2ed773d1` | v1.4 | 39 (same samples) | pilot of the same arms; each replayed right after it finished |

Prompt sets change in place during development, so a run replays with the code of its own
prompt set: the v1.2 runs at commit `4dd2e15606f5e5d2c17eabe8f43cf9026902827b`
(`replay_commit` in `manifest.json`), the v1.3 pilot at `683ef54ff76c28af6f78faa68280dfabd4e5ef99`,
the v1.4 pilot at `9dd9c182ddb9688673df164a0f1b785e5155f326`. The
pipeline config differs between prompt sets only in `prompt_version`
(`config_sha256_by_prompt_set`).

The twelve v1.2 runs share one plan, prompt set and code hashes and cover all 154 labelled
development samples. `manifest.json` pins each run's seal, plan, prompt and code hashes, and the
full development diagnostic evaluation
(`outputs/final-evaluations-v11/20261130T104110Z-71269fd2`, evaluation config v1.2, 12 month
blocks). The earlier evaluation `20261130T103639Z-4444b6e5` (config v1.1) is kept as superseded:
its latency rule missed a machine sleep that Ollama's own clock also counted.
These are development diagnostics, not results. Model responses and evidence texts are not
redistributed.

Known behaviour of prompts v1.2 on the development split: the hierarchical arms answer DOWN on
151/154 (HAF), 146/154 (A5) and 147/154 (A7) samples while 102/154 labels are UP; no specialist
stance is ever positive; confidence takes two or three values. One risk call hit the 512-token
limit and was reused by HAF, A5 and A7 on the same sample. Seven calls, all in the 2023-07 run,
decoded below 5 tokens/s (one through a 14-hour sleep) and are excluded from latency; none in the
eleven 2023-08 … 2024-06 runs.

Known behaviour of prompts v1.3 on the 39 pilot samples: the reasoning fields are written
before each stance and direction, and the technical stance follows the sign of the 20-session
return. The decisions flip to UP instead (HAF 32 UP / 4 DOWN / 3 ABSTAIN; L1, D2 and L2 alike),
no fundamental or news stance is negative, and four risk calls hit the 512-token limit through
unbounded `conflicts` strings.

Known behaviour of prompts v1.4 on the same 39 samples: all 413 calls match their schema and none
hits the 512-token limit. The fundamental specialist is never negative and the news specialist
once. When no specialist leans either way, HAF still answers UP on 9 of 13 samples. L1, D2 and
L2 answer UP on 31-36 of 39. Two calls exceed 4096 prompt plus output tokens. The Macro-F1
differences between v1.2, v1.3 and v1.4 on these samples are within sample-bootstrap noise
(95% intervals about 0.3 wide).
