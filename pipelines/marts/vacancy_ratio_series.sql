-- requires: vacancy_ratio
-- Job vacancies per unemployed person by quarter (whole economy). Above 1 means more vacancies than unemployed people.
CREATE TABLE analytics.vacancy_ratio_series AS
SELECT
    quarter,
    period_start,
    jv_to_ue AS vacancies_per_unemployed
FROM lake_staging.vacancy_ratio;
ALTER TABLE analytics.vacancy_ratio_series ADD PRIMARY KEY (quarter);
