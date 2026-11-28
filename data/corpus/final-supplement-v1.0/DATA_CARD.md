# Corpus supplement for the final protocol — data card

Annual reports for FY2022 and FY2023 that corpus v0.5 lacked for two universe banks, taken
from the issuers' own sites on 2026-11-28. Metadata only: `registry_index.jsonl.gz` uses the
corpus v0.5 row schema and `release.json` pins the acquisition run, its manifest, page file
and this index by hash. Raw PDFs stay in the local evidence store and are not redistributed.

| Issuer | FY | Versions | Pages (text layer) | Locator source |
|---|---|---:|---:|---|
| ACB | 2022 | 12 chapter files (incl. consolidated and separate FS) | 277 (277) | ACB public posts API, category 1100 |
| ACB | 2023 | 1 full signed report + 12 chapter files | 112 (0) + 272 (269) | ACB public posts API, category 1378 |
| BIDV | 2022 | 1 | 131 (131) | BIDV annual-report page |
| BIDV | 2023 | 1 | 99 (99) | BIDV annual-report page |

Acquisition: `outputs/dataset-expansion/runs/final-banks-20261128` (15 files) and
`final-banks-20261128b` (12 ACB 2023 chapters downloaded, the first 15 reused locally without a
network request). robots.txt was read for both hosts; HTTPS allowlist `acb.com.vn`,
`bidv.com.vn`; 27/27 extracted, 0 failed.

Timing evidence kept with the listings (not yet turned into availability):
- ACB CMS `created_at`/`updated_at`: FY2022 chapters 2023-04-20 / 2024-01-12; the full FY2023
  signed report 2024-03-27 / 2024-03-27 (no text layer, OCR not run); FY2023 chapters
  2024-04-04 with updates from 2024-04-04 to 2025-02-26. An update date after creation means
  the held bytes may be a later upload, so availability must wait for the update date.
- BIDV listing shows 20/04/2023 (FY2022) and 30/04/2024 (FY2023); the captured detail pages do
  not repeat these dates, so they still need a capture of the listing itself.

Gaps: Vietcombank FY2022 and FY2023 annual reports are no longer listed on the issuer site
(investor pages and search return 404 or nothing); they were not taken from third-party
mirrors. Availability for these 27 versions is assigned by a later publication-evidence run,
not by this card.
