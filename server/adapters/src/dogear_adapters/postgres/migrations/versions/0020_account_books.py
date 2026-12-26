"""Whose book a book is.

A stored book goes to each account that started a reading session on it or
finished it, and one without either to every account.
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"


def upgrade() -> None:
    _ = op.create_table(
        "account_books",
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("book_id", sa.Uuid, sa.ForeignKey("books.id"), primary_key=True),
    )
    op.execute(
        "INSERT INTO account_books (account_id, book_id) "
        "SELECT reader_id, book_id FROM reading_sessions "
        "UNION SELECT reader_id, book_id FROM finished_books"
    )
    op.execute(
        "INSERT INTO account_books (account_id, book_id) "
        "SELECT accounts.id, books.id FROM accounts CROSS JOIN books "
        "WHERE NOT EXISTS (SELECT 1 FROM account_books WHERE account_books.book_id = books.id)"
    )
