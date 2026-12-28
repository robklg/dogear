"""What a dictionary answered about words, and what of it a kept raw answer was made from."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0031"
down_revision = "0030"


def upgrade() -> None:
    _ = op.create_table(
        "dictionary_entries",
        sa.Column("dictionary", sa.Text, primary_key=True),
        sa.Column("language", sa.Text, primary_key=True),
        sa.Column("word", sa.Text, primary_key=True),
        sa.Column("text", sa.Text, nullable=True),
        sa.Column(
            "sources", postgresql.ARRAY(sa.Text), nullable=False, server_default=sa.text("'{}'")
        ),
        sa.Column("looked_up_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("raw_answers", sa.Column("dictionary", postgresql.JSONB, nullable=True))
