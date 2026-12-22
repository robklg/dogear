"""The book languages of an account, and the format of a language code.

The check on ``books.language`` is added unvalidated, so that no row is read
under a long lock. The next migration validates it.
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    _ = op.create_table(
        "account_book_languages",
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("language", sa.Text, nullable=False),
        sa.CheckConstraint(
            "position BETWEEN 0 AND 9", name=op.f("account_book_languages_position_range_check")
        ),
        sa.CheckConstraint(
            "language ~ '^[a-z]{2}$'", name=op.f("account_book_languages_language_format_check")
        ),
        sa.UniqueConstraint(
            "account_id", "language", name=op.f("account_book_languages_account_id_key")
        ),
    )
    op.execute(
        "ALTER TABLE books ADD CONSTRAINT books_language_format_check "
        "CHECK (language ~ '^[a-z]{2}$') NOT VALID"
    )
