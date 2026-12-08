# Source hashes & Fire Station 36 baseline review — December 6, 2026

Working notes for the final two unhashed tracker sources (`sj-budget-in-brief` and `sj-26-1076`) and the `measure-t-fs36` baseline check. This folder is not published.

## Documents verified, archived, and hashed

Both PDFs were downloaded via browser from `www.sanjoseca.gov` on December 6, 2026 (automated HTTP clients receive HTTP 403 from `sanjoseca.gov`).

| Source id | Official PDF downloaded | Pages | Size | SHA-256 |
| --- | --- | --- | --- | --- |
| `sj-budget-in-brief` | `https://www.sanjoseca.gov/home/showdocument?id=48832` (*2019-2020 Adopted Budget in Brief*) | 12 | 1,649,623 B | `6e06dc4148f8e9042d61ee88cd809d5f066ab3cdd6cad7fd8a2ca6fc8a762b9b` |
| `sj-26-1076` | `https://www.sanjoseca.gov/home/showpublisheddocument/134668/639307660192030000` (*2025-2026 Annual Report*, entire document; linked from City Budget Documents / Legistar file 26-1076) | 380 | 4,829,012 B | `e25d646a89913fca2289bc76b634ff4daf51f26a0bdfce553e66b6cac2d2e5e2` |

Archive copies saved to `data/archive/sj-budget-in-brief.pdf` and `data/archive/sj-26-1076.pdf`. `retrieved_at` updated to `2026-12-06` on both rows in `data/sources.csv`.

## Fire Station 36 baseline check (`measure-t-fs36`)

- **Confirmed in `sj-budget-in-brief`, page 11 ("Capital Budget Highlights"):** Right-hand sidebar titled *"Major Projects to be Completed Over the Next Five Years"* lists **`- New Fire Station 36`** under **`2023-2024 Projects`** (matching `promised_completion = 2024`, `promised_completion_label = FY 2023-24 (budget-document target)`).
- **Removed from baseline row (`accepted_with_edits`):** `baseline_budget_label` previously read `Part of the Measure T public-safety allocation ($227.1M of $650M bond)`. That `$227.1M` figure does not appear in the 2019-2020 Adopted Budget in Brief (page 1 mentions only the `$650 million` bond total; `$227.1M` comes from the Sept. 8, 2026 memo `sj-26-1002`, p. 3). Removing it matches the edits already applied to `measure-t-fs8`, `measure-t-fs32`, and `measure-t-police-training`.
