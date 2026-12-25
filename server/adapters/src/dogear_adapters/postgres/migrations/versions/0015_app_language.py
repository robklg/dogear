"""The app language of an account.

The check on ``accounts.app_language`` is added unvalidated, so that no row is
read under a long lock. The next migration validates it.
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"


def upgrade() -> None:
    op.add_column("accounts", sa.Column("app_language", sa.Text, nullable=True))
    op.execute(
        "ALTER TABLE accounts ADD CONSTRAINT accounts_app_language_format_check "
        "CHECK (app_language ~ '^[a-z]{2}$') NOT VALID"
    )
