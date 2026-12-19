-- requires: occupational_wages
-- Official resident occupational wage percentiles (gross and basic, monthly) by occupation. One row per occupation and year.
-- Coverage per MOM: full-time resident employees of private-sector establishments with at least 25 employees; excludes bonuses.
CREATE TABLE analytics.wage_percentiles_by_occupation AS
SELECT
    year,
    occ_desc AS occupation,
    mthly_gross_wage_25_pctile AS gross_p25,
    mthly_gross_wage_50_pctile AS gross_median,
    mthly_gross_wage_75_pctile AS gross_p75,
    mthly_basic_wage_25_pctile AS basic_p25,
    mthly_basic_wage_50_pctile AS basic_median,
    mthly_basic_wage_75_pctile AS basic_p75
FROM lake_staging.occupational_wages;
ALTER TABLE analytics.wage_percentiles_by_occupation ADD PRIMARY KEY (year, occupation);
