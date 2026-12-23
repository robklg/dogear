"""The moment at which a scan was handed in with the summary of its reading session.

A scan that was handed in before this column existed has none. The storage
adapter reads the stop of its reading session instead.
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.add_column("scans", sa.Column("handed_in_at", sa.DateTime(timezone=True), nullable=True))
