"""The edge of its photo at which the top of a page lies, as the page reader named it.

A page that was stored before this column existed has none: its photo is
gone, so nothing can judge it.
"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"


def upgrade() -> None:
    op.add_column("pages", sa.Column("orientation", sa.Text, nullable=True))
