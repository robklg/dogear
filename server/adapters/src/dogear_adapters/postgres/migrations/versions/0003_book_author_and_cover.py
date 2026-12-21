"""The author of a book, and the cover that a book keeps."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.add_column("books", sa.Column("author", sa.Text, nullable=True))
    _ = op.create_table(
        "book_covers",
        sa.Column("book_id", sa.Uuid, sa.ForeignKey("books.id"), primary_key=True),
        sa.Column("image", sa.LargeBinary, nullable=False),
    )
