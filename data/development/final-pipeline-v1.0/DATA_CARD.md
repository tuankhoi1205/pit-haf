# Final pipeline v1.0 — data card (development runs only)

Runs of the final arms (Q3, L0, L1, D2, L2, HAF, A5, A7) through the temporal gate, with every
model request and raw response stored under `outputs/final-runs/<run>/calls/`. No validation or
test run exists yet; `configs/final_test_lock.json` does not exist, so the test split is refused.

| Run | Prompts | Samples | Status |
|---|---|---:|---|
| `20261128T103057Z-07c56ed2` | v1.0 | 3 (2023-07) | smoke; one synthesis hit the 512-token limit |
| `20261128T104815Z-f1e3833b` | v1.1 | 5 of 13 (2023-07) | interrupted when the session ended; sealed with `INTERRUPTED.json`, never evaluated |
| `20261129T024749Z-36201670` | v1.2 | 12 (2023-07) | complete; replayed without model calls |
| 11 runs `20261130T013733Z-90a7342f` … `20261130T094146Z-32094f72` | v1.2 | 142 (2023-08 … 2024-06, one run per month) | complete; each replayed right after it finished |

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
