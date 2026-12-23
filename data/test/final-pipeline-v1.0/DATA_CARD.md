# Final pipeline v1.0 — data card (test runs)

Runs of all eight final arms (Q3, L0, L1, D2, L2, HAF, A5, A7) on the test split (decisions
2025-01 … 2025-12), with prompt set `final_prompts_v1.4`, under the test lock
`configs/final_test_lock.json` written on 2026-12-11. Each month ran exactly once. Every model
request and raw response is stored under `outputs/final-runs/<run>/calls/`.

| Run | Month | Samples | Model calls |
|---|---|---:|---:|
| `20261211T080508Z-bdc6f9f4` | 2025-01 | 13 | 154 |
| `20261213T031720Z-7f04628a` | 2025-02 | 13 | 154 |
| `20261213T041233Z-73883382` | 2025-03 | 13 | 167 |
| `20261213T051538Z-e4a2fbe5` | 2025-04 | 12 | 160 |
| `20261213T061530Z-ee7be096` | 2025-05 | 12 | 161 |
| `20261213T071452Z-a44c7e2c` | 2025-06 | 13 | 172 |
| `20261213T081723Z-34a513b2` | 2025-07 | 11 | 143 |
| `20261213T090919Z-ff76189c` | 2025-08 | 13 | 174 |
| `20261213T101421Z-be87d6e0` | 2025-09 | 12 | 156 |
| `20261213T111014Z-435b6bb0` | 2025-10 | 13 | 173 |
| `20261213T121208Z-75f113d4` | 2025-11 | 12 | 156 |
| `20261213T130909Z-283dcfcc` | 2025-12 | 12 | 161 |

The twelve runs share the locked plan, prompt set and code hashes. Together they hold
149 samples, each in exactly one run. All 1931 calls match their schema
on the first attempt, and none failed. Each run was replayed without model calls right after it
finished.

Runtime: Ollama 0.40.21 for every run, the same version as the six validation
runs, recorded in `model/version.response.raw`.

One call in the 2025-01 run ran through a machine sleep of about 42 hours
(`calls_spanning_a_machine_sleep` in the manifest). It finished with a schema-valid answer. The
evaluation's latency rule excludes it.

`manifest.json` pins each run's seal, plan, prompt and code hashes, the selection, the call
statuses and the Ollama version. It was built from those fields only.

No test evaluation exists yet. When this manifest was written, no test output had been read:
no direction, label, metric or response body. At that time the test evaluation was waiting for
the reasoning-on variant registered in `docs/research/65-thinking-variant.md` to get its own
lock, so `test_evaluation` is empty in the manifest. The variant stopped at its runtime probe on
the same day (3 of 10 calls schema-valid), so no lock of that variant exists. The Instruct-model
variant in `docs/research/66-instruct-variant.md` was then registered, still before any test
evaluation; the test evaluation waited for that variant's lock or its stop.

The Instruct variant's lock was written on 2026-12-21 at 12:46 UTC. The test was evaluated after
that, on the same day: evaluation `20261221T134800Z-f3e6818d` under the main lock, recorded in
`test_evaluation` of the manifest and in `docs/research/64-final-evaluation.md`. No human RQ3
labels exist. On 2026-12-23 RQ3 was computed with labels from three independent Claude agents, at
the project owner's request (evaluation `20261223T062159Z-0225c26d`); that is a deviation from the
registered protocol, which asks for human labels, and is recorded as such.

Model responses and evidence texts are not redistributed.
