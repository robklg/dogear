"""The goals of an account and of a reading session, and the theme of an account.

A constant default rewrites no row. The database checks neither a skill nor a
theme: the domain holds each list and refuses a stored value that is not on it.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    for table in ("accounts", "reading_sessions"):
        op.add_column(
            table,
            sa.Column(
                "goals",
                postgresql.ARRAY(sa.Text),
                nullable=False,
                server_default=sa.text("'{}'"),
            ),
        )
    op.add_column("accounts", sa.Column("theme", sa.Text, nullable=True))
