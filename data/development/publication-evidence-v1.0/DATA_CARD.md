# Publication evidence v1.0 — data card

Publication-date witnesses and an availability bound for every universe report version
(annual reports and financial statements of the 13 tickers, periods 2022–2025) in the
pinned corpus registry v0.5: **181 versions**.

| Item | Value |
|---|---|
| Registry | `outputs/publication-evidence/20261128T024314Z-bdc5ba87` (replayed byte for byte) |
| Source runs used | `20261128T020244Z-28aedef2` (48/89 sources; all 13 issuer listings; news timeouts at 25 s) |
| Other capture runs kept | first run with a ticker-field decoder bug (`015356Z`), one run stopped by the operator after HTTP 418 (`022048Z`), two paced runs stopped by the provider's HTTP 418 at the first request (`022352Z`, `024213Z`) |
| Evidenced | 133 versions; 48 quarantined without an accepted witness |
| Witness classes | issuer listing only 115, broker feed only 14, both 4 (feed one day later in all 4) |
| Byte-revision warnings | 10 versions whose locator is dated after the witnessed publication; availability waits for that date |
| News feed coverage | 24 ticker-years complete, 7 partial, 34 missing; 174 rows have at least one feed year not complete |

Annual reports with an accepted witness: BID 2024; DPM 2023; GAS 2023–2025; HPG 2022–2025;
MWG 2024; PNJ 2022–2025; REE 2022–2023; SSI 2022, 2024; TCB 2023; VCB 2024; VNM 2023–2024.
ACB and FPT have none yet.

A partial or missing feed year can only delay or remove a feed witness, never make a
document available earlier, because the combined date is the latest accepted witness.
The registry is therefore safe to use but incomplete. A paced supplementing capture is a
new run that names the earlier runs; the next registry is built from all of them.

`manifest.json` pins every capture run, every source URL and body hash, the plan and code
hashes and the hash of each registry file. `gate_coverage.json` counts, per split, the
scheduled samples that could admit at least one evidenced report (availability dates only,
no labels).

Not redistributed: feed pages, issuer listings and evidence rows stay under `outputs/`.
Limits: the broker feed is a relay of exchange disclosures, not the exchange record; issuer
listing dates are the issuer's own claim; byte revisions are inferred from locator dates
only and cannot be ruled out where the locator carries no date.
