"""Validate the check of ``accounts.app_language`` that the last migration added."""

from alembic import op

revision = "0016"
down_revision = "0015"


def upgrade() -> None:
    op.execute("ALTER TABLE accounts VALIDATE CONSTRAINT accounts_app_language_format_check")
