"""Validate the check of ``accounts.given_tier`` that the last migration added."""

from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    op.execute("ALTER TABLE accounts VALIDATE CONSTRAINT accounts_given_tier_check")
