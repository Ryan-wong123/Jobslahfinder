-- requires: reentry_6m_by_age
-- Six-month re-entry rate by age band and quarter. MOM publishes disjoint bands (Below 30, 30 - 39, 40 - 49, 50 - 59, 60 & Over) and
-- cumulative bands (40 & Over, 50 & Over); band_kind says which, so charts do not add overlapping groups. A NULL rate means MOM
-- suppressed the figure (marker "s", small numbers): it is not zero and not missing at random.
CREATE TABLE analytics.reentry_by_age AS
SELECT
    quarter,
    period_start,
    age1 AS age_band,
    CASE WHEN age1 IN ('40 & Over', '50 & Over') THEN 'cumulative' ELSE 'disjoint' END AS band_kind,
    reentry_rate_6mth AS rate_6m,
    (reentry_rate_6mth IS NULL) AS suppressed
FROM lake_staging.reentry_6m_by_age;
ALTER TABLE analytics.reentry_by_age ADD PRIMARY KEY (quarter, age_band);
