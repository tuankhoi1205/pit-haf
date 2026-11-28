# Publication evidence v1.2 — data card

v1.2 adds one reading rule and rebuilds v1.1 from the same sealed captures; it makes no network
request. The v1.0 rule reads a Techcombank list date only after the words "phát hành ngày".
Most Techcombank items print the date at the end of the title after a dash instead
("BCTC 9 tháng năm 2023 – 23/10/2023", "BCTC năm 2023 đã kiểm toán - 28/03/2024"), so 26 TCB
financial statements were quarantined in v1.0 and v1.1.

| Item | Value |
|---|---|
| Registry | `outputs/publication-evidence-v12/20261128T064312Z-f4dd0d80` (replayed byte for byte) |
| Inputs | v1.0 captures `020244Z`, `032549Z`; v1.1 capture `040317Z`; corpus v0.5 and the bank supplement |
| Added Techcombank rows | 249 (link, date) pairs from list titles ending with a dash and a date |
| Evidenced | 205 of 208; the only changes from v1.1 are the 26 TCB statements, every other row is identical |
| Still quarantined | FPT 2024 English annual report, FPT 2024-Q4 English FS (no English feed item, no date on the English IR page), HPG 2024-H1 separate FS (no longer on the HPG list, no feed item) |

A date binds only to the exact document links of its list item, and the v1.0 window (1–400 days
after the period end) still applies, so a file misfiled under an earlier quarter's item is
rejected rather than made available early.

Gate coverage is unchanged from v1.1 for annual reports (133/156 development, 72/78 validation,
153/156 test); the gain is in quarterly and semi-annual statements for TCB.

v1.1 stays as built and replayable; use v1.2 for the final runs.
