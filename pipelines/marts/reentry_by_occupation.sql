-- requires: reentry_6m_by_occupation
-- Six-month re-entry rate by broad occupation group and quarter. NULL rate means suppressed by MOM (marker "s").
CREATE TABLE analytics.reentry_by_occupation AS
SELECT
    quarter,
    period_start,
    occupation1 AS occupation_group,
    reentry_rate_6mth AS rate_6m,
    (reentry_rate_6mth IS NULL) AS suppressed
FROM lake_staging.reentry_6m_by_occupation;
ALTER TABLE analytics.reentry_by_occupation ADD PRIMARY KEY (quarter, occupation_group);
