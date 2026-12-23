"""The framing and the legibility of a page, as the page reader judged them.

A page that was stored before these columns existed has neither: its photo
is gone, so nothing can judge it.
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"


def upgrade() -> None:
    op.add_column("pages", sa.Column("framing", sa.Text, nullable=True))
    op.add_column("pages", sa.Column("legibility", sa.Text, nullable=True))
