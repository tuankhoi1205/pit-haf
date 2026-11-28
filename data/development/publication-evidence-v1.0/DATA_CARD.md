# Publication evidence v1.0 — data card

Publication-date witnesses and an availability bound for every universe report version
(annual reports and financial statements of the 13 tickers, periods 2022–2025) in the
pinned corpus registry v0.5: **181 versions**. The corpus supplement of 2026-11-28
(ACB/BIDV FY2022–FY2023) is not part of this registry.

| Item | Value |
|---|---|
| Registry | `outputs/publication-evidence/20261128T033146Z-0de718bd` (replayed byte for byte) |
| Source runs used, in order | `20261128T020244Z-28aedef2` (48/89 sources, timeouts at 25 s; all 13 issuer listings) and `20261128T032549Z-0d5247ae` (paced 5 s, 90 s timeout; 63/63 sources) |
| Other capture runs kept | first run with a ticker-field decoder bug (`015356Z`), one run stopped by the operator after HTTP 418 (`022048Z`), two paced runs stopped by the provider's HTTP 418 at the first request (`022352Z`, `024213Z`) |
| News feed coverage | 65/65 ticker-years complete |
| Evidenced | 152 versions; 29 quarantined without an accepted witness (26 TCB annual/interim FS without a printed issue date, FPT 2024 English AR, FPT 2024-Q4 FS, HPG 2024-H1 separate FS) |
| Witness classes | issuer listing only 103, broker feed only 33, both 16 |
| Agreement where both exist | 4 same day, 13 within one day, feed later in 12, never earlier; largest gap 5 days (an explanation note filed after the FS) |
| Byte-revision warnings | 12 versions whose locator is dated after the witnessed publication; availability waits for that date |

Annual reports with an accepted witness: ACB 2024; BID 2024; DPM, FPT, GAS, HPG, PNJ, REE, TCB,
VNM 2022–2025; MWG 2022–2024; SSI 2022–2024; VCB 2024.

Superseded registries kept: `022612Z` (partial feed, built before the capture module hashed
its code at start) and `024314Z` (partial feed, 24/65 ticker-years).

`manifest.json` pins every capture run, every source URL and body hash, the plan and code
hashes and the hash of each registry file. `gate_coverage.json` counts, per split, the
scheduled samples that could admit at least one evidenced report (availability dates only,
no labels).

Not redistributed: feed pages, issuer listings and evidence rows stay under `outputs/`.
Limits: the broker feed is a relay of exchange disclosures, not the exchange record; issuer
listing dates are the issuer's own claim; byte revisions are inferred from locator dates
only and cannot be ruled out where the locator carries no date.
