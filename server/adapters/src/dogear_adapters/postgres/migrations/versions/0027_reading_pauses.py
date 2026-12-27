"""The pauses between the reading intervals of a reading session.

A new table only, so no row is rewritten: a reading session without a row in it
has one reading interval, as before.
"""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"


def upgrade() -> None:
    _ = op.create_table(
        "reading_pauses",
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("reading_sessions.id"),
            primary_key=True,
        ),
        sa.Column("place", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resumed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("day", sa.Date, nullable=True),
        sa.CheckConstraint("resumed_at >= stopped_at", name="moments_in_order"),
    )
