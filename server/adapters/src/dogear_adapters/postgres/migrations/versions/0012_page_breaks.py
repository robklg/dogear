"""Whether the text of a reading session runs on from one page to another."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    _ = op.create_table(
        "page_breaks",
        sa.Column(
            "reading_session_id", sa.Uuid, sa.ForeignKey("reading_sessions.id"), primary_key=True
        ),
        sa.Column("first_digest", sa.Text, primary_key=True),
        sa.Column("second_digest", sa.Text, primary_key=True),
        sa.Column("answer", sa.Text, nullable=False),
        sa.Column("model_id", sa.Text, nullable=False),
        sa.Column("instructions_version", sa.Text, nullable=False),
        sa.CheckConstraint("answer IN ('runs_on', 'does_not', 'unclear')", name="answer"),
    )
