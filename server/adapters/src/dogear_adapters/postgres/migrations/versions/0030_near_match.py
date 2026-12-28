"""The word of the book that a typed word with a typing mistake was taken as.

An explanation that was stored before this column existed has none.
"""

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"


def upgrade() -> None:
    op.add_column("word_explanations", sa.Column("near_match", sa.Text, nullable=True))
