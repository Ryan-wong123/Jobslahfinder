"""Re-entry companion, additive step: status history, rights checks, activity log, email suggestions, rule records.

Specification: specs/001-job-search-companion/data-model.md ("New user-owned tables", "System and public tables").
Strictly additive and idempotent, nothing in an existing table is changed or removed:

* creates ``application_status_events`` (append-only), ``insight_settings``, ``rights_checks``, ``activity_log_entries``,
  ``email_suggestions`` (all user-owned, ``ON DELETE CASCADE`` from ``users``) and the system table ``rule_records``;
* backfills one ``application_status_events`` row per existing application with ``source = 'MIGRATION'`` and
  ``occurred_at = applications.updated_at`` (documented as approximate; the old timeline only held ``application_events``),
  joining on ``user_id`` equality so data never crosses users, and guarded so a re-run adds nothing;
* ``downgrade()`` drops only what this revision created.

The data-platform schemas (``lake_raw``, ``lake_staging``, ``analytics``) are created by revision 0014a.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014_reentry_additive"
down_revision = "0013_retire_aggregation"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "application_status_events",
    "insight_settings",
    "rights_checks",
    "activity_log_entries",
    "email_suggestions",
    "rule_records",
)

STATUSES = "'SAVED', 'APPLIED', 'INTERVIEWING', 'OFFER', 'REJECTED', 'WITHDRAWN'"
ACTIVITY_TYPES = (
    "CAREERS_FINDER_QUIZ", "CAREER_COACHING_OR_ADVISORY", "BROWSE_CAREER_CONTENT", "UPDATE_RESUME_ONLINE",
    "SUBMIT_JOB_APPLICATION", "REGISTER_EMPLOYMENT_AGENCY", "CAREER_EVENT_WORKSHOP_SEMINAR",
    "SKILLS_TRAINING_ADVISORY_SSG", "NETWORK_WITH_INDUSTRY_PROFESSIONAL", "APPLY_JOB_ATTACHMENT_PROGRAMME",
    "ATTEND_TRAINING_COURSE", "EMPLOYMENT_RELATED_VOLUNTEER_PROGRAMME", "ATTEND_JOB_INTERVIEW", "OTHER",
)


# Backfill: one MIGRATION event per application that has no status event yet (idempotent, same-user only).
BACKFILL_SQL = """
INSERT INTO application_status_events (user_id, application_id, from_status, to_status, occurred_at, source)
SELECT a.user_id, a.id, NULL, a.status, a.updated_at, 'MIGRATION'
FROM applications a
WHERE NOT EXISTS (
    SELECT 1 FROM application_status_events e
    WHERE e.application_id = a.id AND e.user_id = a.user_id
)
"""


def _in(column: str, values: tuple[str, ...] | str) -> str:
    listed = values if isinstance(values, str) else ", ".join(f"'{v}'" for v in values)
    return f"{column} in ({listed})"


def _existing() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _ts(name: str, *, nullable: bool = False, default: bool = True) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), nullable=nullable, server_default=sa.func.now() if default else None
    )


def _user_fk() -> sa.Column:
    return sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    existing = _existing()

    if "application_status_events" not in existing:
        op.create_table(
            "application_status_events",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            _user_fk(),
            sa.Column(
                "application_id", sa.BigInteger(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
            ),
            sa.Column("from_status", sa.String(30)),
            sa.Column("to_status", sa.String(30), nullable=False),
            _ts("occurred_at"),
            sa.Column("source", sa.String(20), nullable=False),
            sa.Column("email_suggestion_id", sa.BigInteger()),
            sa.CheckConstraint(f"from_status is null or from_status in ({STATUSES})", name="from_status_allowed"),
            sa.CheckConstraint(_in("to_status", STATUSES), name="to_status_allowed"),
            sa.CheckConstraint(_in("source", ("MANUAL", "EMAIL", "MIGRATION")), name="source_allowed"),
        )
        op.create_index("ix_status_events_user_occurred", "application_status_events", ["user_id", "occurred_at"])
        op.create_index(
            "ix_status_events_application_occurred", "application_status_events", ["application_id", "occurred_at"]
        )

    if "insight_settings" not in existing:
        op.create_table(
            "insight_settings",
            sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("no_reply_days", sa.SmallInteger(), nullable=False, server_default="14"),
            _ts("updated_at"),
            sa.CheckConstraint("no_reply_days between 7 and 60", name="no_reply_days_range"),
        )

    if "rights_checks" not in existing:
        op.create_table(
            "rights_checks",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            _user_fk(),
            sa.Column("years_of_service_months", sa.SmallInteger(), nullable=False),
            sa.Column("monthly_salary_cents", sa.Integer(), nullable=False),
            sa.Column("pre_cut_monthly_salary_cents", sa.Integer()),
            sa.Column("offered_benefit_cents", sa.Integer()),
            sa.Column("contract_benefit_clause", sa.String(20), nullable=False),
            sa.Column("contract_benefit_cents", sa.Integer()),
            sa.Column("company_size_band", sa.String(10), nullable=False),
            sa.Column("last_day_of_employment", sa.Date(), nullable=False),
            sa.Column("tadm_deadline", sa.Date(), nullable=False),
            sa.Column("rules_version", sa.String(40), nullable=False),
            sa.Column("remind_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            _ts("reminder_sent_at", nullable=True, default=False),
            _ts("created_at"),
            sa.CheckConstraint("years_of_service_months between 0 and 720", name="service_months_range"),
            sa.CheckConstraint("monthly_salary_cents between 0 and 10000000", name="salary_range"),
            sa.CheckConstraint(
                "pre_cut_monthly_salary_cents is null or pre_cut_monthly_salary_cents between 0 and 10000000",
                name="pre_cut_salary_range",
            ),
            sa.CheckConstraint(
                "offered_benefit_cents is null or offered_benefit_cents between 0 and 1000000000", name="offer_range"
            ),
            sa.CheckConstraint(
                "contract_benefit_cents is null or contract_benefit_cents between 0 and 1000000000",
                name="contract_range",
            ),
            sa.CheckConstraint(
                "(contract_benefit_clause = 'AMOUNT') = (contract_benefit_cents is not null)",
                name="amount_matches_clause",
            ),
            sa.CheckConstraint(
                _in("contract_benefit_clause", ("NONE", "AMOUNT", "UNION_AGREEMENT")), name="clause_allowed"
            ),
            sa.CheckConstraint(_in("company_size_band", ("LT10", "GTE10")), name="size_allowed"),
        )
        op.create_index("ix_rights_checks_user_created", "rights_checks", ["user_id", "created_at"])

    if "activity_log_entries" not in existing:
        op.create_table(
            "activity_log_entries",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            _user_fk(),
            sa.Column("activity_type", sa.String(50), nullable=False),
            sa.Column("occurred_on", sa.Date(), nullable=False),
            sa.Column("note", sa.String(200)),
            sa.Column("application_id", sa.BigInteger(), sa.ForeignKey("applications.id", ondelete="SET NULL")),
            _ts("created_at"),
            sa.CheckConstraint(_in("activity_type", ACTIVITY_TYPES), name="activity_type_allowed"),
            sa.CheckConstraint("note is null or length(note) <= 200", name="note_length"),
        )
        op.create_index("ix_activity_log_user_date", "activity_log_entries", ["user_id", "occurred_on"])

    if "email_suggestions" not in existing:
        op.create_table(
            "email_suggestions",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            _user_fk(),
            sa.Column("content_hash", sa.CHAR(64), nullable=False),
            sa.Column("sender_domain", sa.String(255)),
            sa.Column("received_on", sa.Date()),
            sa.Column("predicted_stage", sa.String(20), nullable=False),
            sa.Column("confidence", sa.Numeric(4, 3), nullable=False),
            sa.Column("model_version", sa.String(40), nullable=False),
            sa.Column("excerpt", sa.String(200)),
            sa.Column("candidates", postgresql.JSONB(), nullable=False),
            sa.Column("state", sa.String(20), nullable=False),
            sa.Column(
                "confirmed_application_id",
                sa.BigInteger(),
                sa.ForeignKey("applications.id", ondelete="SET NULL"),
            ),
            sa.Column("dismiss_reason", sa.String(30)),
            _ts("created_at"),
            _ts("decided_at", nullable=True, default=False),
            sa.UniqueConstraint("user_id", "content_hash", name="uq_email_suggestions_user_hash"),
            sa.CheckConstraint("length(content_hash) = 64", name="content_hash_length"),
            sa.CheckConstraint("confidence >= 0 and confidence <= 1", name="confidence_range"),
            sa.CheckConstraint(
                _in("predicted_stage", ("APPLIED", "INTERVIEW", "OFFER", "REJECTED", "OTHER")), name="stage_allowed"
            ),
            sa.CheckConstraint(_in("state", ("PENDING", "CONFIRMED", "DISMISSED")), name="state_allowed"),
            sa.CheckConstraint(
                "dismiss_reason is null or dismiss_reason in ('WRONG_STAGE', 'WRONG_APPLICATION', 'NOT_JOB_RELATED')",
                name="dismiss_reason_allowed",
            ),
            sa.CheckConstraint("excerpt is null or length(excerpt) <= 200", name="excerpt_length"),
            sa.CheckConstraint("sender_domain is null or length(sender_domain) <= 255", name="sender_domain_length"),
            sa.CheckConstraint(
                "case when jsonb_typeof(candidates) = 'array' then jsonb_array_length(candidates) <= 3 else false end",
                name="candidates_array_max",
            ),
        )
        op.create_index("ix_email_suggestions_user_created", "email_suggestions", ["user_id", "created_at"])
        op.create_index("ix_email_suggestions_state_created", "email_suggestions", ["state", "created_at"])

    if "rule_records" not in existing:
        op.create_table(
            "rule_records",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("rule_key", sa.String(120), nullable=False),
            sa.Column("kind", sa.String(20), nullable=False),
            sa.Column("value_json", postgresql.JSONB(), nullable=False),
            sa.Column("source_url", sa.String(2048), nullable=False),
            sa.Column("verified_on", sa.Date(), nullable=False),
            sa.Column("verified_by", sa.String(120), nullable=False),
            sa.Column("valid_from", sa.Date(), nullable=False),
            sa.Column("valid_until", sa.Date()),
            sa.Column("version", sa.String(40), nullable=False),
            _ts("created_at"),
            sa.UniqueConstraint("rule_key", "version", name="uq_rule_records_key_version"),
            sa.CheckConstraint(_in("kind", ("RETRENCHMENT", "SCHEME", "CPF", "THRESHOLD")), name="kind_allowed"),
            sa.CheckConstraint("source_url like 'https://%'", name="source_https"),
            sa.CheckConstraint("valid_until is null or valid_until > valid_from", name="valid_range"),
        )
        op.create_index("ix_rule_records_key_from", "rule_records", ["rule_key", "valid_from"])

    op.execute(sa.text(BACKFILL_SQL))


def downgrade() -> None:
    existing = _existing()
    for table in reversed(NEW_TABLES):
        if table in existing:
            op.drop_table(table)
