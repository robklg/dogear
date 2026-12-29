"""A book belongs to every account that holds a reading session in it."""

from alembic import op

revision = "0032"
down_revision = "0031"


def upgrade() -> None:
    op.execute(
        "INSERT INTO account_books (account_id, book_id) "
        "SELECT DISTINCT reader_id, book_id FROM reading_sessions "
        "ON CONFLICT DO NOTHING"
    )
