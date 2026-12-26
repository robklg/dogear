"""The day of a reading session, where the reader was.

A column without a default rewrites no row. The reading sessions that are stored
have no day, and so earn nothing.
"""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"


def upgrade() -> None:
    op.add_column("reading_sessions", sa.Column("day", sa.Date, nullable=True))
