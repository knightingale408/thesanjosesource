# The San José Test

A fixed set of 10 questions about past San José City Council decisions. Once a month (first Sunday), Claude scores how many TSJS can answer **from its own pages alone, with a link to the City record**. The score is the headline measure for the certified archive in the equity framework (experiment E2, approved by Jay Dec 8, 2026).

The test idea comes from the Dec 7, 2026 pilot plans ("Before expanding, the platform should answer complex historical civic questions instantly using certified records and citations").

## Scoring rules

- **Yes** only if every part of the question is answered on a published TSJS page (brief, update, item, meeting or tracker page), and the answer links to the City record it rests on.
- **No** if any part is missing, unpublished, or only in repo files, email or notes. A partial answer is No.
- "How each member voted" needs every member named (yes, no, absent, recused), or a tally whose absent and dissenting members are named.
- Questions do not change. New questions go in a new set with its own baseline, so scores stay comparable.
- A No is a gap to fill with records (rows in `data/`, then pages), not a reason to write a new article.

## Questions (set 1, Dec 8, 2026)

| # | Question | Baseline Dec 8, 2026 | Where the answer is, or what is missing |
|---|---|---|---|
| 1 | On Sept. 15, 2026, what tax and fee waiver did Council approve for 3896 Stevens Creek Blvd., and how did each member vote? | No | Brief 1 has the amount (up to $6,934,618, RES2026-290) and a 10-0-1 tally (minutes p. 11), but not who was absent |
| 2 | On Oct. 6, 2026, what loan did Council commit for 1510 North 1st Street, and how did each member vote? | No | Brief 1 has up to $5,700,000 and 10-0-1 (minutes p. 9); absent member not named |
| 3 | On Oct. 6, 2026, what conditions did Council attach to the Arena Hotel / Homekey item, and how did each member vote? | No | Brief 1 has the six-month report-back and 10-0-1 (minutes p. 10); absent member not named |
| 4 | On Nov. 10, 2026, what were the votes on items 3.4 and 10.2, and who voted no? | No | The Clerk confirmed 8-2-0-1 and 9-1-0-1 by email (Nov. 30); no TSJS page carries them |
| 5 | On Nov. 17, 2026, who won the wastewater plant heating contract, for how much, and how did each member vote? | Yes | Brief 4: Blocka Construction, $11,248,000, 9-0-2 with names (draft minutes) |
| 6 | On Nov. 17, 2026, how did each member vote on the pause on data center and large energy use approvals? | Yes | Brief 4: 10-0-1, names listed (draft minutes) |
| 7 | How much more did Council appropriate for Fire Station 8 on Dec. 2, 2025, and how did each member vote? | No | Brief 2 has $900,000, Ordinance 31276 and 10-0 with one absent; absent member not named |
| 8 | When did Council approve the police training center's partial activation to start? | Yes | Tracker: Jan. 1, 2027 (Council action Oct. 20, 2026) |
| 9 | What did Council decide on Dec. 8, 2026 about extending the Clear Channel airport advertising agreement to 2042, and how did each member vote? | No | Brief 6 previews it; outcome not yet recorded |
| 10 | Did Council adopt the data center Energy Reliability Fee on Dec. 8, 2026, at what amount, and with how many votes (the urgency ordinance needs eight)? | No | Brief 6 has $50,101 per megawatt as proposed; outcome not yet recorded |

**Baseline score: 3 of 10** (Dec 8, 2026).

## E2 target

E2 hypothesis: if every Council vote covered by a brief since Oct. 2026 goes into `data/votes.csv` with its minutes citation, and those votes reach the pages, the score rises by 3 (to 6 of 10) by Mar 31, 2027.

## Score log

| Date | Score | Changed since last | Scored by |
|---|---|---|---|
| 2026-12-08 | 3 / 10 | Baseline | Claude |
