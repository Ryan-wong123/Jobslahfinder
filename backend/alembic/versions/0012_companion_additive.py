"""Job Search Companion, additive step: new tables, two users columns and a backfill from the old tables.

Strictly additive and idempotent (specs/001-job-search-companion/data-model.md "Migration sequence"):

* creates the ten Companion tables and adds ``users.inactivity_warned_at`` and
  ``users.migration_notice_dismissed_at``; every create is guarded so a partial earlier run can be completed;
* backfills ``applications``, ``application_events`` and ``drafts`` from ``saved_jobs``, ``cover_letters`` and
  ``application_history`` without touching, changing or removing any old row or table;
* every join between user-owned tables includes ``user_id`` equality, so data never crosses users;
* the backfill is guarded per user by ``applications.migrated_from_job_id`` and can be re-run safely;
* ``downgrade()`` only drops what this revision added (the old tables are untouched). The destructive step that
  retires the old tables is migration 0013, a later phase.

Backfill rules and findings recorded here for the reviewer:

* Saved jobs and jobs with a cover letter become one ``SAVED`` application per (user, job).
* ``application_history`` never recorded an "applied" action (its allowed actions are job_saved, job_unsaved,
  cover_letter_generated, cover_letter_edited and recommendations_refreshed), so there is nothing to map to
  ``APPLIED`` today. The rule is kept as ``APPLIED_HISTORY_ACTIONS`` (empty) so that it is explicit and tested.
* Fields copied from the shared job posting are fitted to the new limits (title and company 200, location 120,
  posting text 20,000, link must be https and at most 2,048 characters, otherwise left empty). The user's own
  writing is never truncated: if a cover letter is longer than the 8,000 characters a draft may hold, the migration
  stops with a count so the owner can decide, in the same way migration 0011 refuses to delete user data.
* Recommendations are not migrated; they are retired (FR-033, Story 7).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0012_companion_additive"
down_revision = "0011_remove_discontinued_sources"
branch_labels = None
depends_on = None

NEW_TABLES = (
    "applications",
    "application_events",
    "fit_checks",
    "drafts",
    "interview_preps",
    "practice_answers",
    "weekly_goals",
    "check_ins",
    "guidance_items",
    "user_ai_consents",
)
NEW_USER_COLUMNS = ("inactivity_warned_at", "migration_notice_dismissed_at")

# Legacy application_history actions that mean "the user applied". None exist today (see module docstring).
APPLIED_HISTORY_ACTIONS: frozenset[str] = frozenset()

MIGRATED_EVENT_BODY = "Migrated from your previous saved jobs"
MAX_DRAFT_CHARS = 8000

APPLICATION_STATUSES = ("SAVED", "APPLIED", "INTERVIEWING", "OFFER", "REJECTED", "WITHDRAWN")
EVENT_KINDS = ("STATUS_CHANGE", "NOTE", "REMINDER_SENT", "INTERVIEW_SET")
DRAFT_KINDS = ("COVER_LETTER", "SHORT_ANSWER")
GUIDANCE_KINDS = ("GUIDE", "ROADMAP", "SALARY_TREND")


def _in(column: str, values: tuple[str, ...], nullable: bool = False) -> str:
    expr = f"{column} in ({', '.join(repr(v) for v in values)})"
    return f"{column} is null or {expr}" if nullable else expr


def _ck(table: str, name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{table}_{name}"))


def _json_array_max(table: str, column: str, maximum: int, nullable: bool = False) -> sa.CheckConstraint:
    prefix = f"{column} is null or " if nullable else ""
    expr = (
        f"{prefix}case when jsonb_typeof({column}) = 'array' "
        f"then jsonb_array_length({column}) <= {maximum} else false end"
    )
    return _ck(table, f"{column}_array_max", expr)


def _fk(column: str, table: str, referred: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{referred}.id"], name=op.f(f"fk_{table}_{column}_{referred}"), ondelete=ondelete
    )


def _now() -> sa.sql.elements.TextClause:
    return sa.text("now()")


def _ts(name: str, *, nullable: bool = False, default_now: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=_now() if default_now else None,
    )


def _has_table(bind, name: str) -> bool:
    return sa.inspect(bind).has_table(name)


def _has_column(bind, table: str, column: str) -> bool:
    return any(c["name"] == column for c in sa.inspect(bind).get_columns(table))


def _create_table(bind, name: str, *elements) -> None:
    if not _has_table(bind, name):
        op.create_table(name, *elements)


def _create_index(bind, name: str, table: str, columns: list, **kwargs) -> None:
    existing = {index["name"] for index in sa.inspect(bind).get_indexes(table)}
    if name not in existing:
        op.create_index(op.f(name), table, columns, **kwargs)


def _pk(table: str) -> sa.Column:
    return sa.Column("id", sa.BigInteger(), sa.Identity(always=False), primary_key=True)


def create_tables(bind) -> None:
    _create_table(
        bind,
        "applications",
        _pk("applications"),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("company", sa.String(200), nullable=False),
        sa.Column("link_url", sa.String(2048)),
        sa.Column("link_key", sa.CHAR(64)),
        sa.Column("posting_text", sa.Text()),
        sa.Column("location", sa.String(120)),
        sa.Column("salary_text", sa.String(120)),
        sa.Column("source_label", sa.String(80)),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("dedupe_key", sa.CHAR(64), nullable=False),
        sa.Column("applied_on", sa.Date()),
        _ts("interview_at", nullable=True),
        _ts("follow_up_at", nullable=True),
        _ts("follow_up_sent_at", nullable=True),
        sa.Column("migrated_from_job_id", sa.BigInteger()),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_applications")),
        _fk("user_id", "applications", "users", "CASCADE"),
        _ck("applications", "status_allowed", _in("status", APPLICATION_STATUSES)),
        _ck("applications", "title_length", "length(trim(title)) >= 1 and length(title) <= 200"),
        _ck("applications", "company_length", "length(trim(company)) >= 1 and length(company) <= 200"),
        _ck(
            "applications",
            "link_url_https",
            "link_url is null or (length(link_url) <= 2048 and link_url like 'https://%')",
        ),
        _ck("applications", "link_key_length", "link_key is null or length(link_key) = 64"),
        _ck("applications", "dedupe_key_length", "length(dedupe_key) = 64"),
        _ck("applications", "posting_text_length", "posting_text is null or length(posting_text) <= 20000"),
        _ck("applications", "location_length", "location is null or length(location) <= 120"),
        _ck("applications", "salary_text_length", "salary_text is null or length(salary_text) <= 120"),
        _ck("applications", "source_label_length", "source_label is null or length(source_label) <= 80"),
    )
    _create_index(bind, "ix_applications_user_status", "applications", ["user_id", "status"])
    _create_index(
        bind, "ix_applications_user_created", "applications", ["user_id", sa.text("created_at DESC")]
    )
    _create_index(bind, "ix_applications_user_link_key", "applications", ["user_id", "link_key"])
    _create_index(bind, "ix_applications_user_dedupe_key", "applications", ["user_id", "dedupe_key"])
    _create_index(
        bind,
        "ix_applications_follow_up_due",
        "applications",
        ["follow_up_at"],
        postgresql_where=sa.text("follow_up_sent_at IS NULL"),
    )

    _create_table(
        bind,
        "application_events",
        _pk("application_events"),
        sa.Column("application_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("body", sa.String(2000)),
        sa.Column("from_status", sa.String(30)),
        sa.Column("to_status", sa.String(30)),
        _ts("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_application_events")),
        _fk("application_id", "application_events", "applications", "CASCADE"),
        _fk("user_id", "application_events", "users", "CASCADE"),
        _ck("application_events", "kind_allowed", _in("kind", EVENT_KINDS)),
        _ck("application_events", "from_status_allowed", _in("from_status", APPLICATION_STATUSES, True)),
        _ck("application_events", "to_status_allowed", _in("to_status", APPLICATION_STATUSES, True)),
        _ck("application_events", "body_length", "body is null or length(body) <= 2000"),
    )
    _create_index(bind, "ix_application_events_application_id", "application_events", ["application_id"])
    _create_index(bind, "ix_application_events_user_id", "application_events", ["user_id"])
    _create_index(
        bind, "ix_application_events_application_created", "application_events", ["application_id", "created_at"]
    )

    _create_table(
        bind,
        "fit_checks",
        _pk("fit_checks"),
        sa.Column("application_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("resume_id", sa.BigInteger()),
        sa.Column("matched_skills", sa.dialects.postgresql.JSONB(), nullable=False),
        sa.Column("missing_skills", sa.dialects.postgresql.JSONB(), nullable=False),
        sa.Column("match_ratio", sa.Numeric(4, 3), nullable=False),
        sa.Column("suggestions", sa.dialects.postgresql.JSONB()),
        sa.Column("ai_used", sa.Boolean(), nullable=False),
        _ts("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fit_checks")),
        _fk("application_id", "fit_checks", "applications", "CASCADE"),
        _fk("user_id", "fit_checks", "users", "CASCADE"),
        _fk("resume_id", "fit_checks", "resumes", "SET NULL"),
        _ck("fit_checks", "match_ratio_range", "match_ratio >= 0 and match_ratio <= 1"),
        _json_array_max("fit_checks", "matched_skills", 50),
        _json_array_max("fit_checks", "missing_skills", 50),
        _json_array_max("fit_checks", "suggestions", 5, nullable=True),
    )
    _create_index(bind, "ix_fit_checks_application_id", "fit_checks", ["application_id"])
    _create_index(bind, "ix_fit_checks_user_id", "fit_checks", ["user_id"])
    _create_index(bind, "ix_fit_checks_resume_id", "fit_checks", ["resume_id"])
    _create_index(bind, "ix_fit_checks_application_created", "fit_checks", ["application_id", "created_at"])

    _create_table(
        bind,
        "drafts",
        _pk("drafts"),
        sa.Column("application_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("prompt_label", sa.String(300)),
        sa.Column("generated_text", sa.Text(), nullable=False),
        sa.Column("edited_text", sa.Text()),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drafts")),
        _fk("application_id", "drafts", "applications", "CASCADE"),
        _fk("user_id", "drafts", "users", "CASCADE"),
        _ck("drafts", "kind_allowed", _in("kind", DRAFT_KINDS)),
        _ck("drafts", "prompt_label_length", "prompt_label is null or length(prompt_label) <= 300"),
        _ck("drafts", "generated_text_length", "length(generated_text) between 1 and 8000"),
        _ck("drafts", "edited_text_length", "edited_text is null or length(edited_text) between 1 and 8000"),
        _ck("drafts", "short_answer_needs_prompt", "kind <> 'SHORT_ANSWER' or prompt_label is not null"),
    )
    _create_index(bind, "ix_drafts_application_id", "drafts", ["application_id"])
    _create_index(bind, "ix_drafts_user_id", "drafts", ["user_id"])
    _create_index(bind, "ix_drafts_application_created", "drafts", ["application_id", "created_at"])

    _create_table(
        bind,
        "interview_preps",
        _pk("interview_preps"),
        sa.Column("application_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("questions", sa.dialects.postgresql.JSONB(), nullable=False),
        sa.Column("negotiation_notes", sa.Text()),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_interview_preps")),
        sa.UniqueConstraint("application_id", name=op.f("uq_interview_preps_application_id")),
        _fk("application_id", "interview_preps", "applications", "CASCADE"),
        _fk("user_id", "interview_preps", "users", "CASCADE"),
        _json_array_max("interview_preps", "questions", 10),
        _ck(
            "interview_preps",
            "negotiation_notes_length",
            "negotiation_notes is null or length(negotiation_notes) <= 4000",
        ),
    )
    _create_index(bind, "ix_interview_preps_user_id", "interview_preps", ["user_id"])

    _create_table(
        bind,
        "practice_answers",
        _pk("practice_answers"),
        sa.Column("prep_id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=False),
        sa.Column("feedback_text", sa.Text()),
        _ts("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_practice_answers")),
        _fk("prep_id", "practice_answers", "interview_preps", "CASCADE"),
        _fk("user_id", "practice_answers", "users", "CASCADE"),
        _ck("practice_answers", "answer_text_length", "length(answer_text) between 1 and 4000"),
        _ck(
            "practice_answers",
            "feedback_text_length",
            "feedback_text is null or length(feedback_text) <= 4000",
        ),
    )
    _create_index(bind, "ix_practice_answers_prep_id", "practice_answers", ["prep_id"])
    _create_index(bind, "ix_practice_answers_user_id", "practice_answers", ["user_id"])

    _create_table(
        bind,
        "weekly_goals",
        _pk("weekly_goals"),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("target_per_week", sa.SmallInteger(), nullable=False),
        sa.Column("nudges_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("email_reminders_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("email_opt_in_prompted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("week_starts_on", sa.SmallInteger(), nullable=False, server_default=sa.text("1")),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_weekly_goals")),
        sa.UniqueConstraint("user_id", name=op.f("uq_weekly_goals_user_id")),
        _fk("user_id", "weekly_goals", "users", "CASCADE"),
        _ck("weekly_goals", "target_per_week_range", "target_per_week between 1 and 50"),
        _ck("weekly_goals", "week_starts_on_range", "week_starts_on between 1 and 7"),
    )

    _create_table(
        bind,
        "check_ins",
        _pk("check_ins"),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("note", sa.String(1000)),
        _ts("created_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_check_ins")),
        _fk("user_id", "check_ins", "users", "CASCADE"),
        _ck("check_ins", "rating_range", "rating between 1 and 5"),
        _ck("check_ins", "note_length", "note is null or length(note) <= 1000"),
    )
    _create_index(bind, "ix_check_ins_user_created", "check_ins", ["user_id", "created_at"])

    # Empty on purpose: the five guide topics are seeded, unpublished, by a later task (T053).
    _create_table(
        bind,
        "guidance_items",
        _pk("guidance_items"),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("official_url", sa.String(2048), nullable=False),
        sa.Column("last_reviewed_on", sa.Date()),
        sa.Column("published", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guidance_items")),
        sa.UniqueConstraint("slug", name=op.f("uq_guidance_items_slug")),
        _ck("guidance_items", "kind_allowed", _in("kind", GUIDANCE_KINDS)),
        _ck("guidance_items", "slug_length", "length(slug) between 1 and 80"),
        _ck("guidance_items", "title_length", "length(title) between 1 and 160"),
        _ck("guidance_items", "summary_length", "length(summary) between 1 and 4000"),
        _ck(
            "guidance_items",
            "official_url_https",
            "length(official_url) <= 2048 and official_url like 'https://%'",
        ),
        _ck("guidance_items", "publish_needs_review_date", "not published or last_reviewed_on is not null"),
    )

    _create_table(
        bind,
        "user_ai_consents",
        _pk("user_ai_consents"),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("notice_version", sa.String(20), nullable=False),
        _ts("consented_at"),
        _ts("withdrawn_at", nullable=True),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_ai_consents")),
        sa.UniqueConstraint("user_id", name=op.f("uq_user_ai_consents_user_id")),
        _fk("user_id", "user_ai_consents", "users", "CASCADE"),
        _ck("user_ai_consents", "notice_version_length", "length(notice_version) between 1 and 20"),
    )


def add_user_columns(bind) -> None:
    for column in NEW_USER_COLUMNS:
        if not _has_column(bind, "users", column):
            op.add_column("users", sa.Column(column, sa.DateTime(timezone=True), nullable=True))


# ----------------------------------------------------------------------------------------------------------------
# Backfill (T008)
# ----------------------------------------------------------------------------------------------------------------

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def _single_line(value: str | None, limit: int, *, fallback: str | None = None) -> str | None:
    text = " ".join(_CONTROL.sub(" ", value or "").split())[:limit].strip()
    return text or fallback


def _salary_text(row) -> str | None:
    values = [value for value in (row.salary_min, row.salary_max) if value is not None]
    if not values:
        return None
    low, high = min(values), max(values)
    amount = f"{low:,.0f}" if low == high else f"{low:,.0f}-{high:,.0f}"
    parts = [row.salary_currency, amount]
    if row.salary_period:
        parts.append(f"per {row.salary_period}")
    return _single_line(" ".join(part for part in parts if part), 120)


def _check_no_oversized_user_text(bind) -> None:
    oversized = bind.execute(
        sa.text(
            "SELECT count(*) FROM cover_letters WHERE length(generated_text) > :limit "
            "OR length(edited_text) > :limit"
        ),
        {"limit": MAX_DRAFT_CHARS},
    ).scalar()
    if oversized:
        raise RuntimeError(
            f"Refusing to migrate: {oversized} cover letter(s) exceed {MAX_DRAFT_CHARS} characters and would "
            "be truncated. Review them first; no data was changed."
        )


def backfill(bind) -> dict[str, int]:
    """Copy saved jobs, applied history and cover letters into the Companion tables. Safe to run repeatedly.

    Returns the number of rows created per table (all zero on a re-run).
    """
    # Imported here so the migration keeps working as a plain script and so key derivation is exactly what the
    # application uses for duplicate detection.
    from app.services.links import InvalidLinkError, application_dedupe_key, validate_link

    for table in ("saved_jobs", "cover_letters", "application_history", "job_postings", "job_sources"):
        if not _has_table(bind, table):
            return {"applications": 0, "application_events": 0, "drafts": 0, "applied": 0}
    _check_no_oversized_user_text(bind)

    applied_actions = sorted(APPLIED_HISTORY_ACTIONS)
    applied_clause = "UNION ALL SELECT h.user_id, h.job_id, min(h.action_time) FROM application_history h " \
        "WHERE h.job_id IS NOT NULL AND h.action_type = ANY(:applied) GROUP BY h.user_id, h.job_id" \
        if applied_actions else ""
    # One candidate per (user, job): saved jobs, jobs that have a cover letter, and (if any) applied history.
    # A job a user has saved and later unsaved leaves no saved_jobs row, so it is correctly not migrated.
    candidates = bind.execute(
        sa.text(  # nosec B608 - the only interpolated fragment is a constant chosen in this file, never input
            f"""
            SELECT c.user_id, c.job_id, min(c.seen_at) AS first_seen,
                   jp.title, jp.company, jp.location, jp.job_url, jp.description,
                   jp.salary_min, jp.salary_max, jp.salary_currency, jp.salary_period,
                   js.source_name
            FROM (
                SELECT s.user_id, s.job_id, s.saved_at AS seen_at FROM saved_jobs s
                UNION ALL
                SELECT l.user_id, l.job_id, l.created_at FROM cover_letters l
                {applied_clause}
            ) c
            JOIN job_postings jp ON jp.id = c.job_id
            LEFT JOIN job_sources js ON js.id = jp.source_id
            WHERE NOT EXISTS (
                SELECT 1 FROM applications a
                WHERE a.user_id = c.user_id AND a.migrated_from_job_id = c.job_id
            )
            GROUP BY c.user_id, c.job_id, jp.title, jp.company, jp.location, jp.job_url, jp.description,
                     jp.salary_min, jp.salary_max, jp.salary_currency, jp.salary_period, js.source_name
            ORDER BY c.user_id, c.job_id
            """
        ),
        {"applied": applied_actions} if applied_actions else {},
    ).fetchall()

    now = datetime.now(timezone.utc)
    rows = []
    for row in candidates:
        title = _single_line(row.title, 200, fallback="Untitled role")
        company = _single_line(row.company, 200, fallback="Unknown company")
        link_url = link_key = None
        try:
            link = validate_link(row.job_url or "")
            link_url, link_key = link.url, link.link_key
        except InvalidLinkError:
            pass  # a legacy link that is not a plain https reference is left empty, never fetched or guessed
        description = _CONTROL.sub(" ", row.description or "").strip()[:20000] or None
        rows.append(
            {
                "user_id": row.user_id,
                "title": title,
                "company": company,
                "link_url": link_url,
                "link_key": link_key,
                "posting_text": description,
                "location": _single_line(row.location, 120),
                "salary_text": _salary_text(row),
                "source_label": _single_line(row.source_name, 80),
                "status": "SAVED",
                "dedupe_key": application_dedupe_key(title, company),
                "migrated_from_job_id": row.job_id,
                "created_at": row.first_seen or now,
            }
        )
    created_applications = len(rows)
    if rows:
        bind.execute(
            sa.text(
                "INSERT INTO applications (user_id, title, company, link_url, link_key, posting_text, location, "
                "salary_text, source_label, status, dedupe_key, migrated_from_job_id, created_at) VALUES "
                "(:user_id, :title, :company, :link_url, :link_key, :posting_text, :location, :salary_text, "
                ":source_label, :status, :dedupe_key, :migrated_from_job_id, :created_at)"
            ),
            rows,
        )

    applied = 0
    if applied_actions:
        applied = bind.execute(
            sa.text(
                """
                UPDATE applications a SET status = 'APPLIED', applied_on = h.first_applied::date
                FROM (
                    SELECT user_id, job_id, min(action_time) AS first_applied FROM application_history
                    WHERE job_id IS NOT NULL AND action_type = ANY(:applied) GROUP BY user_id, job_id
                ) h
                WHERE a.user_id = h.user_id AND a.migrated_from_job_id = h.job_id AND a.status = 'SAVED'
                """
            ),
            {"applied": applied_actions},
        ).rowcount

    events = bind.execute(
        sa.text(
            """
            INSERT INTO application_events (application_id, user_id, kind, body, from_status, to_status, created_at)
            SELECT a.id, a.user_id, 'STATUS_CHANGE', CAST(:body AS varchar), NULL, a.status, a.created_at
            FROM applications a
            WHERE a.migrated_from_job_id IS NOT NULL
              AND NOT EXISTS (
                SELECT 1 FROM application_events e
                WHERE e.application_id = a.id AND e.user_id = a.user_id
                  AND e.kind = 'STATUS_CHANGE' AND e.body = CAST(:body AS varchar)
              )
            """
        ),
        {"body": MIGRATED_EVENT_BODY},
    ).rowcount

    drafts = bind.execute(
        sa.text(
            """
            INSERT INTO drafts (application_id, user_id, kind, prompt_label, generated_text, edited_text,
                                created_at, updated_at)
            SELECT a.id, l.user_id, 'COVER_LETTER', NULL, l.generated_text, l.edited_text, l.created_at, l.updated_at
            FROM cover_letters l
            JOIN applications a ON a.user_id = l.user_id AND a.migrated_from_job_id = l.job_id
            WHERE NOT EXISTS (
                SELECT 1 FROM drafts d
                WHERE d.user_id = l.user_id AND d.application_id = a.id
                  AND d.kind = 'COVER_LETTER' AND d.created_at = l.created_at
            )
            """
        )
    ).rowcount
    return {
        "applications": created_applications,
        "application_events": events,
        "drafts": drafts,
        "applied": applied,
    }


def upgrade() -> None:
    bind = op.get_bind()
    create_tables(bind)
    add_user_columns(bind)
    backfill(bind)


def downgrade() -> None:
    """Drop only what this revision added. The old tables were never touched, so nothing needs restoring."""
    bind = op.get_bind()
    for table in reversed(NEW_TABLES):
        if _has_table(bind, table):
            op.drop_table(table)
    for column in NEW_USER_COLUMNS:
        if _has_column(bind, "users", column):
            op.drop_column("users", column)
