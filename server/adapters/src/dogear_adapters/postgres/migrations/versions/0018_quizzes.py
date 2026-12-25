"""What the summary of a reading session got wrong or left out, the questions on it
and their answers. The scores of the tables before it stay as they are.
"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    _ = op.create_table(
        "reading_session_assessments",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("reading_sessions.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("model_id", sa.Text, nullable=False),
        sa.Column("rubric_version", sa.Text, nullable=False),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False),
    )
    _ = op.create_table(
        "assessment_findings",
        sa.Column(
            "assessment_id",
            sa.Uuid,
            sa.ForeignKey("reading_session_assessments.id"),
            primary_key=True,
        ),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("summary_quote", sa.Text, nullable=False),
        sa.Column("passage_quote", sa.Text, nullable=False),
        sa.CheckConstraint("kind IN ('misunderstanding', 'missing')", name="kind"),
    )
    _ = op.create_table(
        "questions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "assessment_id",
            sa.Uuid,
            sa.ForeignKey("reading_session_assessments.id"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("first_option", sa.Text, nullable=False),
        sa.Column("second_option", sa.Text, nullable=False),
        sa.Column("third_option", sa.Text, nullable=False),
        sa.Column("right_option", sa.Integer, nullable=False),
        sa.Column("quote", sa.Text, nullable=False),
        sa.Column("page", sa.Integer, nullable=True),
        sa.UniqueConstraint("assessment_id", "position"),
        sa.CheckConstraint("right_option BETWEEN 0 AND 2", name="right_option_in_range"),
    )
    _ = op.create_table(
        "answers",
        sa.Column("question_id", sa.Uuid, sa.ForeignKey("questions.id"), primary_key=True),
        sa.Column("chosen_option", sa.Integer, nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("chosen_option BETWEEN 0 AND 2", name="chosen_option_in_range"),
    )
    _ = op.create_table(
        "pending_reading_session_assessments",
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("reading_sessions.id"),
            primary_key=True,
        ),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("language", sa.Text, nullable=True),
        sa.CheckConstraint("language ~ '^[a-z]{2}$'", name="language_format"),
    )
