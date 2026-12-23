"""The photo that a photo was taken in place of.

No foreign key: a device sends a retake also to a core server that lacks the
earlier photo, as after a restore from a backup.
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"


def upgrade() -> None:
    op.add_column("scans", sa.Column("retake_of", sa.Uuid, nullable=True))
