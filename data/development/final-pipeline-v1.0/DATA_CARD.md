# Final pipeline v1.0 — data card (development runs only)

Runs of the final arms (Q3, L0, L1, D2, L2, HAF, A5, A7) through the temporal gate, with every
model request and raw response stored under `outputs/final-runs/<run>/calls/`. No validation or
test run exists yet; `configs/final_test_lock.json` does not exist, so the test split is refused.

| Run | Prompts | Samples | Status |
|---|---|---:|---|
| `20261128T103057Z-07c56ed2` | v1.0 | 3 (2023-07) | smoke; one synthesis hit the 512-token limit |
| `20261128T104815Z-f1e3833b` | v1.1 | 5 of 13 (2023-07) | interrupted when the session ended; sealed with `INTERRUPTED.json`, never evaluated |
| `20261129T024749Z-36201670` | v1.2 | 12 (2023-07) | complete; 156/156 schema-valid calls; replayed without model calls |

`manifest.json` pins each run's seal, plan, prompt and code hashes and the development
diagnostic evaluation (`outputs/final-evaluations/20261129T175420Z-50b13c78`, one month block,
not a result). Model responses and evidence texts are not redistributed.

Known issues to watch on the full development split: retrieval arms answer almost only DOWN on
this month, confidence is nearly constant (0.75), and one call's wall time includes a machine
sleep (about 14 hours), so latency statistics must exclude calls whose wall time far exceeds the
model's own durations.
