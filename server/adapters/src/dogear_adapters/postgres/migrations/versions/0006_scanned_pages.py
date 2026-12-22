"""The pages that readers scan, and the books that they finish.

The index is made with its table, while the table is empty.
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    _ = op.create_table(
        "scans",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "reading_session_id", sa.Uuid, sa.ForeignKey("reading_sessions.id"), nullable=False
        ),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model_id", sa.Text, nullable=False),
    )
    op.create_index("scans_reading_session_id_idx", "scans", ["reading_session_id"])
    _ = op.create_table(
        "pages",
        sa.Column("scan_id", sa.Uuid, sa.ForeignKey("scans.id"), primary_key=True),
        sa.Column("position", sa.Integer, primary_key=True),
        sa.Column("number", sa.Integer, nullable=True),
        sa.Column("words", sa.Integer, nullable=False),
        sa.Column("digest", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=True),
    )
    _ = op.create_table(
        "finished_books",
        sa.Column("reader_id", sa.Uuid, sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("book_id", sa.Uuid, sa.ForeignKey("books.id"), primary_key=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), primary_key=True),
    )
