-- requires: reentry_6m_overall, reentry_12m_overall
-- Share of retrenched residents back in employment within 6 and 12 months, by quarter of retrenchment (all residents).
CREATE TABLE analytics.reentry_series AS
SELECT
    a.quarter,
    a.period_start,
    a.reentry_rate_6mth AS rate_6m,
    b.reentry_rate_12mth AS rate_12m
FROM lake_staging.reentry_6m_overall a
LEFT JOIN lake_staging.reentry_12m_overall b USING (quarter);
ALTER TABLE analytics.reentry_series ADD PRIMARY KEY (quarter);
