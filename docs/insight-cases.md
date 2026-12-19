# Personal insights: hand-calculated seeded case

Prepared by hand before the code ran, asserted in `backend/app/tests/test_insights.py` (spec SC-108). "Now" is 2026-12-18 12:00 UTC, the no-reply threshold is 14 days and weeks start on Monday.

| App | Status now | Moves (to status on date) | Fit score |
|-----|-----------|---------------------------|-----------|
| A | OFFER | APPLIED 11-01, INTERVIEWING 11-05, OFFER 11-20 | 0.80 |
| B | REJECTED | APPLIED 11-02, REJECTED 11-12 | 0.30 |
| C | APPLIED | APPLIED 11-03 | 0.50 |
| D | APPLIED | APPLIED 11-04 | 0.90 |
| E | INTERVIEWING | APPLIED 11-05, INTERVIEWING 11-15 | 0.75 |
| F | APPLIED | APPLIED 12-10 | 0.20 |
| G | SAVED | none | none |
| H | WITHDRAWN | APPLIED 11-08, WITHDRAWN 11-09 | none |

Expected results:

- **Funnel**: saved 8, applied 7 (A to F and H), interviewing 2 (A, E), offer 1 (A), rejected 1 (B), withdrawn 1 (H).
- **Days to first reply**: A 4, B 10, E 10, so 3 replies, fewer than 5, so only the count is shown. A withdrawal is not a reply.
- **No reply after 14 days**: applied on or before 12-04 are A, B, C, D, E, H (6; F is only 8 days old); still APPLIED are C and D, so 2 of 6 = 33.3%. With a 7-day threshold F counts too: 3 of 7.
- **Applications per week** (Monday weeks): 26 Oct 1 (A, applied Sunday 1 Nov), 2 Nov 5 (B, C, D, E and H, applied Sunday 8 Nov), 7 Dec 1 (F), all other weeks 0.
- **Fit against interviews**: lower fit (under 0.4): B, F, none interviewed, 0 of 2; medium (0.4 to 0.7): C, 0 of 1; higher (0.7 and over): A, D, E with A and E interviewed, 2 of 3. All groups are under 5, so counts only.
