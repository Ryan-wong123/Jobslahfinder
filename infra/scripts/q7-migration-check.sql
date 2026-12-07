-- Q-7 / T027: compare the old records with what migration 0012 created, per user, without printing personal data.
-- Read-only: only temporary views are created, then the transaction is set read only and rolled back at the end. Users appear as u1, u2, ... in id order; no ids, emails or text are shown.
-- Run it on a throwaway restored copy (docs/MIGRATION_NOTES.md), never as a write.
--   psql -X -v ON_ERROR_STOP=1 -f infra/scripts/q7-migration-check.sql
-- Result 1: one row per user. Result 2: totals. Every "problem" column must be 0 and `verdict` must be OK.
BEGIN;

CREATE TEMP VIEW q7_expected AS
  SELECT s.user_id, s.job_id FROM saved_jobs s JOIN job_postings jp ON jp.id = s.job_id
  UNION
  SELECT c.user_id, c.job_id FROM cover_letters c JOIN job_postings jp ON jp.id = c.job_id;

CREATE TEMP VIEW q7_migrated AS
  SELECT id, user_id, migrated_from_job_id AS job_id FROM applications WHERE migrated_from_job_id IS NOT NULL;

CREATE TEMP VIEW q7_per_user AS
SELECT
  u.id AS user_id,
  (SELECT count(*) FROM saved_jobs s WHERE s.user_id = u.id)                          AS old_saved_jobs,
  (SELECT count(*) FROM cover_letters c WHERE c.user_id = u.id)                       AS old_cover_letters,
  (SELECT count(*) FROM application_history h WHERE h.user_id = u.id)                 AS old_history_rows,
  (SELECT count(*) FROM q7_expected e WHERE e.user_id = u.id)                         AS expected_applications,
  (SELECT count(*) FROM q7_migrated m WHERE m.user_id = u.id)                         AS migrated_applications,
  -- problems (each must be 0)
  (SELECT count(*) FROM q7_expected e WHERE e.user_id = u.id
     AND NOT EXISTS (SELECT 1 FROM q7_migrated m WHERE m.user_id = e.user_id AND m.job_id = e.job_id)) AS missing_applications,
  (SELECT count(*) FROM q7_migrated m WHERE m.user_id = u.id
     AND NOT EXISTS (SELECT 1 FROM q7_expected e WHERE e.user_id = m.user_id AND e.job_id = m.job_id)) AS unexplained_applications,
  (SELECT count(*) FROM cover_letters c JOIN job_postings jp ON jp.id = c.job_id WHERE c.user_id = u.id
     AND NOT EXISTS (
       SELECT 1 FROM drafts d JOIN q7_migrated m ON m.id = d.application_id
       WHERE d.user_id = c.user_id AND m.user_id = c.user_id AND m.job_id = c.job_id
         AND d.kind = 'COVER_LETTER' AND d.created_at = c.created_at
         AND d.generated_text = c.generated_text AND d.edited_text IS NOT DISTINCT FROM c.edited_text
     ))                                                                                AS missing_or_changed_drafts,
  (SELECT count(*) FROM q7_migrated m WHERE m.user_id = u.id
     AND NOT EXISTS (SELECT 1 FROM application_events ev WHERE ev.application_id = m.id AND ev.user_id = m.user_id)) AS missing_events,
  (SELECT count(*) FROM drafts d JOIN applications a ON a.id = d.application_id
     WHERE d.user_id = u.id AND a.user_id <> d.user_id)                                AS cross_user_drafts
FROM users u
WHERE EXISTS (SELECT 1 FROM saved_jobs s WHERE s.user_id = u.id)
   OR EXISTS (SELECT 1 FROM cover_letters c WHERE c.user_id = u.id)
   OR EXISTS (SELECT 1 FROM application_history h WHERE h.user_id = u.id)
   OR EXISTS (SELECT 1 FROM q7_migrated m WHERE m.user_id = u.id);

SET TRANSACTION READ ONLY;

\echo '== Result 1: per user (anonymised) =='
SELECT 'u' || row_number() OVER (ORDER BY user_id) AS usr,
       old_saved_jobs, old_cover_letters, old_history_rows, expected_applications, migrated_applications,
       missing_applications, unexplained_applications, missing_or_changed_drafts, missing_events, cross_user_drafts,
       CASE WHEN missing_applications + unexplained_applications + missing_or_changed_drafts + missing_events + cross_user_drafts = 0
            THEN 'OK' ELSE 'PROBLEM' END AS verdict
FROM q7_per_user ORDER BY user_id;

\echo '== Result 2: totals =='
SELECT count(*) AS users_with_old_data,
       coalesce(sum(old_saved_jobs), 0) AS old_saved_jobs, coalesce(sum(old_cover_letters), 0) AS old_cover_letters,
       coalesce(sum(old_history_rows), 0) AS old_history_rows,
       coalesce(sum(expected_applications), 0) AS expected_applications, coalesce(sum(migrated_applications), 0) AS migrated_applications,
       coalesce(sum(missing_applications + unexplained_applications + missing_or_changed_drafts + missing_events + cross_user_drafts), 0) AS total_problems,
       CASE WHEN coalesce(sum(missing_applications + unexplained_applications + missing_or_changed_drafts + missing_events + cross_user_drafts), 0) = 0
            THEN 'OK' ELSE 'PROBLEM' END AS verdict
FROM q7_per_user;

\echo '== Result 3: old rows that cannot be migrated (job posting missing) =='
SELECT (SELECT count(*) FROM saved_jobs s WHERE NOT EXISTS (SELECT 1 FROM job_postings jp WHERE jp.id = s.job_id)) AS saved_jobs_without_posting,
       (SELECT count(*) FROM cover_letters c WHERE NOT EXISTS (SELECT 1 FROM job_postings jp WHERE jp.id = c.job_id)) AS cover_letters_without_posting;

ROLLBACK;
