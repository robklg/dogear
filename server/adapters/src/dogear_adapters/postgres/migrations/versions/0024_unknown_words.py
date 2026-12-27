"""The words that a reader did not know, their explanations and their underlines.

New tables, a column without a default and a column with a constant default
rewrite no row. A stored question asks about no word, and a stored scan has no
underlined word. The word of a question has no foreign key: deleting the book
of a word leaves the question that another reading session asked about it. The
database checks no list of ways: the domain holds it.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0024"
down_revision = "0023"


def upgrade() -> None:
    _ = op.create_table(
        "named_words",
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("reading_sessions.id"),
            primary_key=True,
        ),
        sa.Column("named_at", sa.DateTime(timezone=True), nullable=False),
    )
    _ = op.create_table(
        "unknown_words",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "reading_session_id",
            sa.Uuid,
            sa.ForeignKey("named_words.reading_session_id"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("way", sa.Text, nullable=False),
        sa.UniqueConstraint("reading_session_id", "position"),
    )
    _ = op.create_table(
        "word_explanations",
        sa.Column("word_id", sa.Uuid, sa.ForeignKey("unknown_words.id"), primary_key=True),
        sa.Column("explanation", sa.Text, nullable=False),
        sa.Column("quote", sa.Text, nullable=False),
        sa.Column("page", sa.Integer, nullable=True),
    )
    op.add_column("questions", sa.Column("unknown_word_id", sa.Uuid, nullable=True))
    op.add_column(
        "scans",
        sa.Column(
            "underlined",
            postgresql.ARRAY(sa.Text),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
