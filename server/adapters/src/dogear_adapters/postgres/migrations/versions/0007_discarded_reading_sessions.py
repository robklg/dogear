"""The identifiers of the reading sessions that their readers discarded.

No foreign key: the reading session is deleted, and its start may never have arrived.
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    _ = op.create_table(
        "discarded_reading_sessions",
        sa.Column("reading_session_id", sa.Uuid, primary_key=True),
    )
