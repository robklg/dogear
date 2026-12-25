"""What happened in a reading session, in an app language."""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade() -> None:
    _ = op.create_table(
        "retellings",
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("story_note_sets.reading_session_id"),
            primary_key=True,
        ),
        sa.Column("language", sa.Text, primary_key=True),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("model_id", sa.Text, nullable=False),
        sa.Column("instructions_version", sa.Text, nullable=False),
        sa.CheckConstraint("language ~ '^[a-z]{2}$'", name="language_format"),
        sa.CheckConstraint("length(text) BETWEEN 1 AND 1000", name="text_length"),
    )
