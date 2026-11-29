# Final statement-line tool v1.0 — data card

Resolved consolidated statement lines for the statement-line tool of the final arms (L2, HAF,
A5; A7 never reads them). Built with the frozen v0.2 resolver (parser v0.13, statement locator
v0.2, concept catalogue v0.1, v0.2 identity checks) and no model call.

| Item | Value |
|---|---|
| Run | `outputs/final-statement-tool/20261128T101247Z-e492f271` |
| Selection | universe annual reports and annual financial statements, FY2021–FY2025, text layer, separate statements excluded, from catalogue v0.5 and the bank supplement: 75 versions |
| Located consolidated block | 21 (TCB 6, VNM 4, FPT 3, HPG 3, DPM 2, GAS 2, VCB 1) |
| No complete block | 54 (all 24 ACB chapter files, BID 3, PNJ 4, REE 5, SSI 4, others) |
| Failed accounting identities | 0 |
| Concepts resolved (of 10) | total_resources 20, total_liabilities 19, total_equity 18, operating_cash_flow 18, total_assets 17, profit_after_tax 14, net_cash_flow 14, cash_end 14, net_revenue 13, total_operating_income 7 |

A version without a located block gives the arms no lines; nothing is estimated. Lines are
read only for versions that the temporal gate admits at the decision time, and the gate is
applied in the pipeline, not here. `manifest.json` lists every version and status with the
code and plan hashes. Resolved values stay in `outputs/` and are not redistributed.
