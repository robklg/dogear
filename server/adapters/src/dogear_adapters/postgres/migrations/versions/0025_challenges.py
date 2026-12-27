"""The challenges that are offered to a reader, their answers and their questions.

New tables only, so no row is rewritten. The book of a challenge and the word
of its question have no foreign key: a deleted book leaves both. The database
checks no list of kinds or choices: the domain holds them.
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"


def upgrade() -> None:
    _ = op.create_table(
        "challenges",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("reader_id", sa.Uuid, sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("offered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("offered_on", sa.Date, nullable=False),
        sa.Column("target", sa.Integer, nullable=False),
        sa.Column("usual", sa.Integer, nullable=True),
        sa.Column("book_id", sa.Uuid, nullable=True),
        sa.UniqueConstraint("reader_id", "offered_on"),
    )
    _ = op.create_table(
        "challenge_answers",
        sa.Column("challenge_id", sa.Uuid, sa.ForeignKey("challenges.id"), primary_key=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("choice", sa.Text, primary_key=True),
        sa.Column("day", sa.Date, nullable=False),
    )
    _ = op.create_table(
        "challenge_questions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("challenge_id", sa.Uuid, sa.ForeignKey("challenges.id"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("first_option", sa.Text, nullable=False),
        sa.Column("second_option", sa.Text, nullable=False),
        sa.Column("third_option", sa.Text, nullable=False),
        sa.Column("right_option", sa.Integer, nullable=False),
        sa.Column("quote", sa.Text, nullable=False),
        sa.Column("page", sa.Integer, nullable=True),
        sa.Column("unknown_word_id", sa.Uuid, nullable=True),
        sa.UniqueConstraint("challenge_id", "position"),
        sa.CheckConstraint("right_option BETWEEN 0 AND 2", name="right_option_in_range"),
    )
    _ = op.create_table(
        "challenge_question_answers",
        sa.Column(
            "question_id", sa.Uuid, sa.ForeignKey("challenge_questions.id"), primary_key=True
        ),
        sa.Column("chosen_option", sa.Integer, nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("chosen_option BETWEEN 0 AND 2", name="chosen_option_in_range"),
    )
