"""The kind of a question, and where the quote of a finding is.

A constant default rewrites no row. The questions that are stored count as
basic, and the findings that are stored as not quoted, because no code checked
their quotes. The database checks no list of kinds: the domain holds it and
refuses a stored value that is not on it.
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"


def upgrade() -> None:
    op.add_column(
        "questions",
        sa.Column("kind", sa.Text, nullable=False, server_default=sa.text("'basic'")),
    )
    op.add_column(
        "assessment_findings",
        sa.Column("quoted", sa.Boolean, nullable=False, server_default=sa.text("false")),
    )
    op.add_column("assessment_findings", sa.Column("page", sa.Integer, nullable=True))
