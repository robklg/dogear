"""The photos of pages and the raw answers that an instance keeps for its retention period.

A photo on which no page was found has no scan, so no key of a kept photo
refers to one.
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"


def upgrade() -> None:
    _ = op.create_table(
        "kept_photos",
        sa.Column("scan_id", sa.Uuid, primary_key=True),
        sa.Column(
            "reading_session_id", sa.Uuid, sa.ForeignKey("reading_sessions.id"), nullable=False
        ),
        sa.Column("media_type", sa.Text, nullable=False),
        sa.Column("photo", sa.LargeBinary, nullable=False),
        sa.Column("kept_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("kept_photos_reading_session_id_idx", "kept_photos", ["reading_session_id"])
    _ = op.create_table(
        "raw_answers",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "reading_session_id", sa.Uuid, sa.ForeignKey("reading_sessions.id"), nullable=False
        ),
        sa.Column("scan_id", sa.Uuid, sa.ForeignKey("kept_photos.scan_id"), nullable=True),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("stop_reason", sa.Text, nullable=False),
        sa.Column("model_id", sa.Text, nullable=False),
        sa.Column("instructions_version", sa.Text, nullable=False),
        sa.Column("kept_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("own_language", sa.Text, nullable=True),
        sa.Column("youngest", sa.Integer, nullable=True),
        sa.Column("oldest", sa.Integer, nullable=True),
    )
    op.create_index("raw_answers_reading_session_id_idx", "raw_answers", ["reading_session_id"])
