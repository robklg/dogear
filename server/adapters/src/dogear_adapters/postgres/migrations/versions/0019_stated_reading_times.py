"""The reading time that a reader states for a reading session."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    _ = op.create_table(
        "stated_reading_times",
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("reading_sessions.id"),
            primary_key=True,
        ),
        sa.Column("minutes", sa.Integer, nullable=False),
        sa.Column("stated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("minutes > 0", name="minutes_above_zero"),
    )
