# Final pipeline, Instruct variant v1.0 — data card (test runs)

Runs of the four registered arms (L1, D2, L2, HAF) of the Instruct-model variant on the test split
(decisions 2025-01 … 2025-12), with prompt set `final_prompts_v1.4`, under the variant's own lock
`configs/final_test_lock_instruct_v1_0.json` written on 2026-12-21. Each month ran exactly once.
Registration, rules and results: `docs/research/66-instruct-variant.md`.

| Run | Month | Samples | Model calls |
|---|---|---:|---:|
| `20261221T232851Z-74878a29` | 2025-01 | 13 | 127 |
| `20261222T001843Z-737c2099` | 2025-02 | 13 | 127 |
| `20261222T010435Z-13b8c426` | 2025-03 | 13 | 128 |
| `20261222T015307Z-e340a3f3` | 2025-04 | 12 | 120 |
| `20261222T023958Z-8a965a9e` | 2025-05 | 12 | 119 |
| `20261222T032542Z-c8763f61` | 2025-06 | 13 | 129 |
| `20261222T041503Z-e307faa0` | 2025-07 | 11 | 110 |
| `20261222T045646Z-c44aab9a` | 2025-08 | 13 | 129 |
| `20261222T054520Z-f5b24b26` | 2025-09 | 12 | 118 |
| `20261222T062914Z-8590fb3d` | 2025-10 | 13 | 128 |
| `20261222T071703Z-30d936d7` | 2025-11 | 12 | 120 |
| `20261222T080331Z-9f3b5937` | 2025-12 | 12 | 119 |

The twelve runs share the locked config, prompt set and code hashes. Together they hold 149 samples,
each in exactly one run. All 1474 calls match their schema, no response has a reasoning part, and no
call was suspended by the system. Each run was replayed without model calls right after it finished.

Model: `qwen3:4b-instruct-2507-q4_K_M`. Runtime: a frozen copy of Ollama 0.40.24 for every run, the
version pinned in the lock. The main runs used 0.40.21, so a comparison with them mixes the model and
the runtime version.

The test was evaluated on 2026-12-22 (`20261222T093352Z-e79ca712`) and compared with the main runs
under both locks (`20261222T093626Z-166c4ae6`). This is a registered secondary analysis; the main
v1.4 results stay the primary results. RQ3 is not registered for this variant.

`manifest.json` pins each run's seal, config, prompt, code and runner hashes, the selection, the call
statuses, the longest call and the Ollama version, plus the hashes of the two results.

Model responses and evidence texts are not redistributed.
