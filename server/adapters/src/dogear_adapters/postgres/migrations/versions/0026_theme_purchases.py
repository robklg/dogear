"""The themes that accounts bought, each with the price that was paid.

A new table only, so no row is rewritten. The database checks no list of
themes: the domain holds it and refuses a stored value that is not on it.
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"


def upgrade() -> None:
    _ = op.create_table(
        "theme_purchases",
        sa.Column("account_id", sa.Uuid, sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("theme", sa.Text, primary_key=True),
        sa.Column("price", sa.Integer, nullable=False),
        sa.Column("bought_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("price > 0", name="price_above_zero"),
    )
