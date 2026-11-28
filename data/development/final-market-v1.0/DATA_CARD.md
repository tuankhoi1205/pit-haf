# Final market panel v1.0 — data card

Inputs for the locked final protocol v1.0: daily bars for the 13 universe tickers and
VNINDEX, the observed session calendar, corporate-action ex-date witnesses and the
390 scheduled samples with their 5-session labels.

| Item | Value |
|---|---|
| Capture | `outputs/final-market-sources/20261128T014326Z-9914c85a` (27/27 sources HTTP 200, no retries, no cookies or credentials) |
| Panel | `outputs/final-market-panels/20261128T014348Z-3e4cfecd` (replayed byte for byte from the capture) |
| Window | 2023-01-03 .. 2026-01-30, 768 VNINDEX sessions; each ticker has all 768 |
| Prices | VNDIRECT `stock_prices` (thousand VND x1000 = VND, raw fields) and `vnmarket_prices` (index points) |
| Events | Vietcap IQ DIV/ISS events, 90 rows |
| Ex-dates | 73 sessions: 56 named by all three witnesses, 2 by Vietcap + adjustment factor, 15 by Vietcap only (ESOP/private placements) |
| Quarantine | 1 bar (VNM 2025-05-13: close outside the high/low range) |
| Samples | 390 = 13 tickers x 30 months; 379 labelled, 11 inside an ex-date window |

`manifest.json` pins every source URL and body hash, the plan, protocol and code hashes
and the hash of each panel file. `summary.json` is the panel summary. Direction counts
are reported only for development and validation; test-period directions are not
summarized.

Not redistributed: provider responses, bars, events and labels stay under `outputs/`.
Rights for vendor data are not established; the panel is for local research only.
Limits: one vendor without fallback; raw prices are not adjusted, so windows with an
ex-date are left unlabelled instead of adjusted; Vietcap event dates and the vendor's
adjusted series are provider claims, not exchange records.
