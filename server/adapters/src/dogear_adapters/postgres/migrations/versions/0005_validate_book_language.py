"""Validate the format check of ``books.language`` that the last migration added."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.execute("ALTER TABLE books VALIDATE CONSTRAINT books_language_format_check")
