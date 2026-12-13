# data/votes.csv — Council vote records

Repo-only file (under `data/`, which `.github/scripts/publish.py` excludes from the public site). There is no public page for this file yet.

## Purpose

One row per City Council money item where the City Clerk’s minutes are published and linked, with a per-member vote when the minutes support it. Used later for “Since our last brief” and related reporting. Do not invent votes, dates, amounts or statuses.

## Columns (tracker-style CSV)

| Field | Meaning |
|---|---|
| `meeting_date` | Council meeting date (`YYYY-MM-DD`). |
| `item_number` | Agenda item number as on the agenda (e.g. `6.1`, `8.1`). |
| `item_title` | Short title of the item. |
| `money_amount` | Plain number, no `$`/commas. Empty = not stated in the minutes/brief. |
| `outcome` | Short result: `approved`, `denied`, `continued`, `dropped`, etc. |
| `mahan` … `foley` | One column per councilmember (last-name slug). Cell values: `yes`, `no`, `abstain`, `absent`, `recused`. Empty only when the minutes do not support a per-member call. |
| `minutes_status` | `clerk_draft` when the row comes from minutes the Council has not approved yet; `approved` once the Council approves them. Required. When draft minutes are approved, re-check every cell against the approved version before changing the status. |
| `minutes_url` | Full Legistar minutes URL with GUID (`View.ashx?M=M&ID=…&GUID=…&G=…`). Never a Web API link. |
| `brief_url` | Canonical brief URL that covers this item, e.g. `https://thesanjosesource.com/brief/4/`. |

## Councilmember columns (as of Nov. 2026)

Stable last-name slugs, Mayor first, then members in the roll-call order used in recent minutes:

`mahan`, `kamei`, `campos`, `tordillos`, `cohen`, `ortiz`, `mulcahy`, `doan`, `candelas`, `casey`, `foley`

When a seat changes, add a new column; do not rename historical columns. Note the seat change in a commit message.

## When to add a row

- Minutes are posted **and** linked with a full GUID URL.
- The brief (or this file’s source note) records the outcome from those minutes.
- Per-member cells are filled only when the minutes name yes/no/absent/etc. If the minutes say only “carried unanimously” and name absents, yes = present members and absent = named absents, as already done on the brief — do not guess the rest.

If minutes are not posted yet, leave the file without that row (do not invent).

## Current rows

Nov. 17, 2026 items 6.1, 6.2 and 8.1 from Brief #4, citing the draft minutes linked there (`minutes_status` = `clerk_draft`, set Dec. 2026). Money amounts for 6.1 and 6.2 are the contract figures stated in that brief (`11248000` and `16885000`); 8.1 has no posted cost estimate.

Oct. 6, 2026 items 8.1 and 8.2 (added Dec. 8, 2026, experiment E2). Source: the Oct. 6 minutes, approved by Council Oct. 20, 2026 (signature block), pp. 8–11. Roll call: "Absent Councilmembers: None." Both items "carried unanimously" (10-0-1; Absent: Candelas), so yes = the other ten members. 8.1 amount is the loan commitment "of up to $5,700,000" (RES2026-318); 8.2 has no amount in the minutes.

Sept. 15, 2026 item 8.1 (added Dec. 12, 2026, experiment E2). Source: the Sept. 15 minutes, approved by Council Oct. 20, 2026 (signature block, p. 16), item 8.1 on pp. 11–12. Regular session roll call: "Absent Councilmembers: All present." The item "carried unanimously" (10-0-1; Absent: Tordillos); the minutes record that Tordillos attended virtually and left at 4:03 p.m. So yes = the other ten members. Amount is the waiver "in an amount up to $6,934,618" (RES2026-290).

Dec. 2, 2025 item 2.11 (added Dec. 12, 2026, experiment E2). Source: the Dec. 2, 2025 minutes, approved by Council Jan. 13, 2026 (signature block, p. 19), item 2.11 on p. 7. Consent calendar "carried unanimously" (10-0-1; Absent: Ortiz), so yes = the other ten members. Amount is the $900,000 appropriation increase stated in Brief #2; the same action also approved a $210,520 contingency increase (to $1,263,120), which is not in `money_amount`.

Copies of both approved minutes, as Jay supplied them on Dec. 11, 2026 (Legistar refuses cloud reads, so the `minutes_url` links could not be re-opened to confirm they now serve the approved file):

| File | SHA-256 |
|---|---|
| `data/archive/sj-minutes-2026-09-15-approved.pdf` | `015cf41059116cdfb8fc85b5b123d7b3e9b7ae624d7646be4c28b0092888a87d` |
| `data/archive/sj-minutes-2025-12-02-approved.pdf` | `9f087ab5a34f76d41fd8bb1f3aa49474ccf2c9c0c9081b7f3e508bb36a52bc80` |

## Draft minutes copies (added Dec. 12, 2026)

Jay supplied these on Dec. 12, 2026. Both are **City Clerk drafts**: the Council or committee has not approved them, so their page numbers and votes can still change. Re-check them against the approved versions once those are posted.

| File | Meeting | Status | SHA-256 |
|---|---|---|---|
| `data/archive/sj-minutes-2026-12-01-draft.pdf` | City Council, Dec. 1, 2026 (24 pp.) | Draft ("Approved at Council on:" blank) | `678fb4826ebd0c3620a5262d4f60ca02a97f155746d66db3029f0b43b4224168` |
| `data/archive/sj-rogc-cow-minutes-2026-12-02-draft.pdf` | Rules and Open Government Committee / Committee of the Whole, Dec. 2, 2026 (3 pp.) | Draft | `535824b8d12b327cee7e9eedc75db90265d6c81bc20093987379c51f6dcafe6b` |

Dec. 1 check: the three `clerk_draft` rows for 2026-12-01 (items 2.15, 8.1, 8.3) match this draft. Each action reads (11-0-0): 2.15 on p. 10 (RES2026-377), 8.1 on p. 19 (Ordinance No. 31417 passed for publication), and 8.3 on p. 21 (RES2026-388). No row changed.

Dec. 2 committee: it approved the Dec. 8, 2026 final agenda, with items 8.1 and 10.2 heard last and not before 4:00 p.m., and the Dec. 15, 2026 draft agenda. Both votes were 3-0-2 (Absent: Cohen, Kamei). This is a committee meeting, not a Council vote, so it gets no `votes.csv` row.
