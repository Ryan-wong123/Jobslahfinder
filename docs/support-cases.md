# Support Navigator: six prepared profiles

These profiles were prepared by hand from the verified rules (`backend/app/data/rules/schemes.yml`: SWDA Jobseeker Support page, MOM Annex A, SWDA GRIT page,
togetherforbetter.gov.sg) before the evaluator ran. They are asserted by `backend/app/tests/test_support_navigator.py` (spec SC-106) and can be entered by hand at
`/support` (quickstart step). Verdict words: **eligible** = appears to qualify, **no** = does not appear to qualify, **check** = confirm with the agency.
Common inputs unless stated: age 45, retrenched, 12 months worked in the past year, average income S$4,500, property annual value S$25,000, no Jobseeker Support payout in the past 3 years, currently unemployed.

| Profile | Jobseeker Support | SkillsFuture Level-Up | Mid-Career Pathways | Career Conversion | GRIT | Career Health SG |
|---|---|---|---|---|---|---|
| P1 retrenched citizen aged 45 (common inputs) | eligible | eligible | eligible | check | check | check |
| P2 citizen aged 38, income S$6,200, 8 months worked | no | no | no | check | check | check |
| P3 PR, employer closed, aged 29, 10 months worked, income S$3,800, AV S$18,000 | eligible | no | no | check | check | check |
| P4 citizen aged 25, never employed, graduated 2026 | no | no | no | check | eligible | check |
| P5 citizen aged 52, resigned, income S$5,000 | no | eligible | eligible | check | check | check |
| P6 work-pass holder aged 35, retrenched, income S$3,000 | no | no | no | no | no | check |

"Check" appears where an official condition cannot be answered from the questionnaire (for example employer participation or an agency assessment). Every result shows the
failing or unknown condition, the official page, and the date the rule was verified. If a rule is unverified or past its valid-until date the scheme shows "could not be checked" instead of a verdict.
