"""Audit retention after account deletion (tasks.md T082, research R-15, FR-029).

Revision ``0012b`` chains after ``0012a`` and before the later destructive retirement migration (0013). It is a new
revision, not an edit to 0012, because 0012 is already applied in production.

- Drops the ``audit_logs.user_id`` foreign key (it was ``ON DELETE SET NULL``) so the numeric user id survives.
- Adds ``audit_logs.subject_deleted_at``: set when the account a row is about is deleted. A daily task removes the
  row 12 months later. Personal fields (IP address, user agent, details) are stripped at deletion time.
"""
import sqlalchemy as sa
from alembic import op

revision = "0012b_companion_audit_retention"
down_revision = "0012a_companion_guidance_seed"
branch_labels = None
depends_on = None

TABLE = "audit_logs"
INDEX = "ix_audit_logs_subject_deleted_at"


def _user_fk_names(bind) -> list[str]:
    return [
        fk["name"]
        for fk in sa.inspect(bind).get_foreign_keys(TABLE)
        if fk["constrained_columns"] == ["user_id"] and fk.get("name")
    ]


def upgrade() -> None:
    bind = op.get_bind()
    for name in _user_fk_names(bind):
        op.drop_constraint(name, TABLE, type_="foreignkey")
    columns = {column["name"] for column in sa.inspect(bind).get_columns(TABLE)}
    if "subject_deleted_at" not in columns:
        op.add_column(TABLE, sa.Column("subject_deleted_at", sa.DateTime(timezone=True), nullable=True))
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes(TABLE)}
    if INDEX not in indexes:
        op.create_index(INDEX, TABLE, ["subject_deleted_at"])


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_index(INDEX, TABLE)
    op.drop_column(TABLE, "subject_deleted_at")
    # Rows that point at a user id that no longer exists cannot keep the foreign key.
    bind.execute(sa.text("UPDATE audit_logs SET user_id = NULL WHERE user_id IS NOT NULL AND user_id NOT IN (SELECT id FROM users)"))
    op.create_foreign_key("fk_audit_logs_user_id_users", TABLE, "users", ["user_id"], ["id"], ondelete="SET NULL")
