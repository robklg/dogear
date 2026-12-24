"""The story notes of reading sessions, and those that are still to be written."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    _ = op.create_table(
        "pending_story_notes",
        sa.Column(
            "reading_session_id", sa.Uuid, sa.ForeignKey("reading_sessions.id"), primary_key=True
        ),
        sa.Column("change_id", sa.Uuid, nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
    )
    _ = op.create_table(
        "story_note_sets",
        sa.Column(
            "reading_session_id", sa.Uuid, sa.ForeignKey("reading_sessions.id"), primary_key=True
        ),
        sa.Column("model_id", sa.Text, nullable=False),
        sa.Column("instructions_version", sa.Text, nullable=False),
    )
    _ = op.create_table(
        "story_notes",
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("story_note_sets.reading_session_id"),
            primary_key=True,
        ),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("who", sa.Text, nullable=True),
        sa.Column("what", sa.Text, nullable=False),
        sa.Column("why", sa.Text, nullable=True),
        sa.Column("quote", sa.Text, nullable=False),
        sa.Column("quoted", sa.Boolean, nullable=False),
        sa.Column("page", sa.Integer, nullable=True),
        sa.CheckConstraint("kind IN ('event', 'character', 'open_question')", name="kind"),
    )
