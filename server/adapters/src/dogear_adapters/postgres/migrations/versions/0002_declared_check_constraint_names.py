"""Give three check constraints the names that the schema declares.

The first migration passed whole names, and the naming convention of the
schema made a longer name of each. A rename keeps the constraint and its
rows. A later migration passes a name through ``op.f``, or the part that
the schema passes, such as ``role``.
"""

from alembic import op

revision = "0002"
down_revision = "0001"

RENAMED = (
    ("accounts", "accounts_accounts_role_check_check", "accounts_role_check"),
    (
        "reading_sessions",
        "reading_sessions_reading_sessions_moments_in_order_check_check",
        "reading_sessions_moments_in_order_check",
    ),
    (
        "assessments",
        "assessments_assessments_score_in_range_check_check",
        "assessments_score_in_range_check",
    ),
)


def upgrade() -> None:
    for table, built, declared in RENAMED:
        op.execute(
            "-- squawk-ignore renaming-object\n"
            f"ALTER TABLE {table} RENAME CONSTRAINT {built} TO {declared}"
        )
