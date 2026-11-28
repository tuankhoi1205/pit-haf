# Publication evidence v1.1 — data card

v1.1 extends the frozen v1.0 registry to the corpus supplement (ACB/BIDV FY2022–FY2023) and
adds two issuer evidence sources. The v1.0 code, captures and rules are reused unchanged.

| Item | Value |
|---|---|
| Registry | `outputs/publication-evidence-v11/20261128T040353Z-865e34d4` (replayed byte for byte) |
| Base captures (v1.0, read through v1.0 code) | `20261128T020244Z-28aedef2`, `20261128T032549Z-0d5247ae` |
| v1.1 capture | `outputs/publication-evidence-v11-sources/20261128T040317Z-7c82a37b`: 4 ACB posts API pages and the BIDV report listing, 5/5, paced, no retries |
| Registries | corpus v0.5 (181 versions) and `data/corpus/final-supplement-v1.0` (27 versions), both pinned by SHA-256 |
| Evidenced | 179 of 208; all 27 supplement versions; the 181 v0.5 rows equal v1.0 except BID 2024, which gains a BIDV listing witness with an unchanged availability |
| Witness patterns | issuer listing 104, broker feed 32, feed + issuer listing 18, feed + ACB CMS record 25, none 29 |
| Revision bounds | 35 versions wait for a later date: 12 from dated locators (v1.0) and 23 ACB files whose CMS record was updated after creation |

New evidence classes:
- `issuer_cms_record` (ACB): the posts API record of the exact file. `created_at` (UTC, read as
  a +07:00 calendar day) is a publication witness. A later `updated_at` means the file may have
  been replaced, so availability waits for the update day: ACB FY2022 chapters from 2024-01-13,
  most FY2023 chapters from 2024-05-25 (one from 2024-09-17, one from 2025-02-27), the full
  signed FY2023 report (no text layer) from 2024-03-29.
- `issuer_listing_date` (BIDV): `publishdate` of the listing item embedded in the BIDV report
  page, bound to the exact file link or to the detail page that holds the document
  (FY2022 2023-04-20 by file link, FY2023 2024-04-30 by detail page).

Gate coverage (`gate_coverage.json`, availability dates only, no labels): samples with an
admissible annual report rise to 133/156 development, 72/78 validation and 153/156 test. The
remaining test gap is VCB before its FY2024 report (2025-04-18); VCB FY2022–FY2023 reports are
not on the issuer site.

Not redistributed: listings and evidence rows stay under `outputs/`. Limits: CMS timestamps and
listing dates are the issuer's own claims; a CMS update may be a metadata edit rather than a
file change, and treating it as a revision only delays availability.
