"""The birth date and the given tier of an account, and a hand-in without a summary.

The check on ``accounts.given_tier`` is added unvalidated, so that no row is read
under a long lock. The next migration validates it.
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    op.add_column("accounts", sa.Column("birth_date", sa.Date, nullable=True))
    op.add_column("accounts", sa.Column("given_tier", sa.Text, nullable=True))
    op.execute(
        "ALTER TABLE accounts ADD CONSTRAINT accounts_given_tier_check "
        "CHECK (given_tier IN ('starter', 'explorer', 'navigator')) NOT VALID"
    )
    op.add_column(
        "reading_sessions",
        sa.Column("completed_without_summary_at", sa.DateTime(timezone=True), nullable=True),
    )
