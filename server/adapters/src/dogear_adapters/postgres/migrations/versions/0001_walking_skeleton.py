"""Accounts, sign-ins, books, reading sessions, summaries and assessments."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None

MOMENT = sa.DateTime(timezone=True)


def upgrade() -> None:
    _ = op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("name_key", sa.Text, nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.UniqueConstraint("name_key", name="accounts_name_key_key"),
        sa.CheckConstraint("role IN ('reader', 'parent')", name="accounts_role_check"),
    )
    _ = op.create_table(
        "sign_ins",
        sa.Column("token_digest", sa.LargeBinary, primary_key=True),
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("expires_at", MOMENT, nullable=False),
    )
    _ = op.create_table(
        "books",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("language", sa.Text, nullable=False),
        sa.Column("page_count", sa.Integer, nullable=True),
        sa.Column("added_at", MOMENT, nullable=False),
    )
    _ = op.create_table(
        "reading_sessions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("reader_id", sa.Uuid, sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("book_id", sa.Uuid, sa.ForeignKey("books.id"), nullable=False),
        sa.Column("started_at", MOMENT, nullable=False),
        sa.Column("stopped_at", MOMENT, nullable=True),
        sa.CheckConstraint(
            "stopped_at >= started_at", name="reading_sessions_moments_in_order_check"
        ),
    )
    _ = op.create_table(
        "summaries",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "reading_session_id", sa.Uuid, sa.ForeignKey("reading_sessions.id"), nullable=False
        ),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("written_at", MOMENT, nullable=False),
        sa.UniqueConstraint("reading_session_id", name="summaries_reading_session_id_key"),
    )
    _ = op.create_table(
        "assessments",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("summary_id", sa.Uuid, sa.ForeignKey("summaries.id"), nullable=False),
        sa.Column("score", sa.Integer, nullable=False),
        sa.Column("model_id", sa.Text, nullable=False),
        sa.Column("rubric_version", sa.Text, nullable=False),
        sa.Column("assessed_at", MOMENT, nullable=False),
        sa.UniqueConstraint("summary_id", name="assessments_summary_id_key"),
        sa.CheckConstraint("score BETWEEN 0 AND 100", name="assessments_score_in_range_check"),
    )
    _ = op.create_table(
        "pending_assessments",
        sa.Column("summary_id", sa.Uuid, sa.ForeignKey("summaries.id"), primary_key=True),
        sa.Column("due_at", MOMENT, nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
    )
