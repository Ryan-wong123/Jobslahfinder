#!/usr/bin/env bash
# Operator-only, idempotent role provisioning for new and existing databases.
# Run on the VM after migrations; passwords are read from the postgres process
# environment, never interpolated by a shell or passed on the command line.
set -Eeuo pipefail
docker compose exec -T postgres sh -c 'psql -X -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' <<'SQL'
\getenv app_password APP_DB_PASSWORD
\getenv worker_password WORKER_DB_PASSWORD
\getenv maintenance_password MAINTENANCE_DB_PASSWORD
\getenv owner POSTGRES_USER
SET log_statement = 'none';
SET log_min_error_statement = 'panic';
SELECT 'CREATE ROLE jobapp_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='jobapp_runtime') \gexec
SELECT 'CREATE ROLE jobapp_worker LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='jobapp_worker') \gexec
SELECT 'CREATE ROLE jobapp_maintenance LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='jobapp_maintenance') \gexec
SELECT format('ALTER ROLE jobapp_runtime PASSWORD %L', :'app_password') \gexec
SELECT format('ALTER ROLE jobapp_worker PASSWORD %L', :'worker_password') \gexec
SELECT format('ALTER ROLE jobapp_maintenance PASSWORD %L', :'maintenance_password') \gexec
ALTER ROLE jobapp_runtime NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE jobapp_worker NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE jobapp_maintenance NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO jobapp_runtime, jobapp_worker, jobapp_maintenance;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO jobapp_runtime;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO jobapp_runtime;
REVOKE ALL ON audit_logs FROM jobapp_runtime;
GRANT SELECT, INSERT ON audit_logs TO jobapp_runtime;
-- Erasing an account removes personal detail from that user's audit rows (FR-029). Only these columns may change, so who
-- did what (user_id, event_type, target, outcome, created_at) stays tamper-proof and rows can still not be deleted.
GRANT UPDATE (ip_address, user_agent, details_json, subject_deleted_at) ON audit_logs TO jobapp_runtime;
REVOKE ALL ON alembic_version FROM jobapp_runtime;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM jobapp_worker;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM jobapp_worker;
GRANT SELECT ON resumes TO jobapp_worker;
GRANT SELECT, INSERT, UPDATE ON resume_extractions TO jobapp_worker;
GRANT SELECT, UPDATE ON email_deliveries TO jobapp_worker;
GRANT INSERT ON audit_logs TO jobapp_worker;
GRANT SELECT (id, created_at) ON audit_logs TO jobapp_worker;
GRANT USAGE ON SEQUENCE resume_extractions_id_seq, audit_logs_id_seq TO jobapp_worker;
-- The maintenance service runs the scheduled jobs that read or erase user data (due reminders, weekly nudges, inactivity
-- deletion, audit retention). It never parses uploads or talks to the internet. It may delete audit rows only because
-- retention requires it; it cannot change who did what (only the four erasure columns are updatable).
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO jobapp_maintenance;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO jobapp_maintenance;
REVOKE ALL ON audit_logs FROM jobapp_maintenance;
GRANT SELECT, INSERT, DELETE ON audit_logs TO jobapp_maintenance;
GRANT UPDATE (ip_address, user_agent, details_json, subject_deleted_at) ON audit_logs TO jobapp_maintenance;
REVOKE ALL ON alembic_version FROM jobapp_maintenance;
-- Re-entry companion (spec FR-063, data-model.md "Roles and grants"). Status history is append-only for the application and
-- the maintenance job: rows are inserted, never updated; they are removed only by account erasure or by the foreign key's
-- cascade when an application is deleted, so DELETE stays granted. rule_records is read-only at runtime (loaded by migration).
DO $reentry$
BEGIN
  IF to_regclass('application_status_events') IS NOT NULL THEN
    REVOKE UPDATE ON application_status_events FROM jobapp_runtime, jobapp_maintenance;
  END IF;
  IF to_regclass('rule_records') IS NOT NULL THEN
    REVOKE INSERT, UPDATE, DELETE ON rule_records FROM jobapp_runtime, jobapp_maintenance;
  END IF;
END
$reentry$;
-- Administrators see pipeline run history and data quality (spec FR-059): the web role may read the run, batch, source and check
-- metadata, but never the raw rows. Only when the data-platform schemas exist (migration 0014a).
DO $meta$
BEGIN
  IF to_regclass('lake_raw.pipeline_runs') IS NOT NULL THEN
    GRANT USAGE ON SCHEMA lake_raw TO jobapp_runtime;
    GRANT SELECT ON lake_raw.sources, lake_raw.batches, lake_raw.pipeline_runs, lake_raw.pipeline_check_results TO jobapp_runtime;
  END IF;
END
$meta$;
-- The data pipeline role (offline batch container) is optional: it is created only when PIPELINE_DB_PASSWORD is set in the
-- postgres container environment. It can write the three data schemas and nothing else; it cannot read any user table.
\getenv pipeline_password PIPELINE_DB_PASSWORD
\if :{?pipeline_password}
SELECT 'CREATE ROLE jobapp_pipeline LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='jobapp_pipeline') \gexec
SELECT format('ALTER ROLE jobapp_pipeline PASSWORD %L', :'pipeline_password') \gexec
ALTER ROLE jobapp_pipeline NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE ALL ON SCHEMA public FROM jobapp_pipeline;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM jobapp_pipeline;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM jobapp_pipeline;
GRANT USAGE, CREATE ON SCHEMA lake_raw, lake_staging, analytics TO jobapp_pipeline;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA lake_raw, lake_staging, analytics TO jobapp_pipeline;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA lake_raw, lake_staging, analytics TO jobapp_pipeline;
-- The web application reads the analytics layer (public insights, benchmarks) and nothing else from the data schemas.
GRANT USAGE ON SCHEMA analytics TO jobapp_runtime;
GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO jobapp_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE jobapp_pipeline IN SCHEMA analytics GRANT SELECT ON TABLES TO jobapp_runtime;
\endif
-- The scraper role is retired. A database that still has it (production does) loses its login and every privilege;
-- the role itself is kept so that older backups, which mention it in their grants, still restore.
DO $retire$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'jobapp_scraper') THEN
    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM jobapp_scraper;
    REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM jobapp_scraper;
    REVOKE ALL ON SCHEMA public FROM jobapp_scraper;
    ALTER ROLE jobapp_scraper NOLOGIN;
  END IF;
END
$retire$;
SQL
echo "Restricted database roles provisioned."
