"""Alembic runs this module to apply the migrations to one database, or to write their SQL."""

from alembic import context
from sqlalchemy import NullPool, create_engine

from dogear_adapters.postgres.schema import metadata

# A migration that waits for a lock makes every later query on that table
# wait behind it. With these settings it gives up and is applied again. The
# migration lint refuses SQL without them.
TIMEOUTS = ("SET lock_timeout = '5s'", "SET statement_timeout = '60s'")


def write_sql() -> None:
    """Offline mode: no database. The migration lint reads the SQL."""
    context.configure(dialect_name="postgresql", target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        for setting in TIMEOUTS:
            context.execute(setting)
        context.run_migrations()


def apply() -> None:
    url = context.config.get_main_option("sqlalchemy.url")
    if url is None:
        raise RuntimeError("the migrations need a database URL")
    # Without a pool the connection ends with this block, also when a migration fails.
    engine = create_engine(url, poolclass=NullPool)
    with engine.connect() as connection:
        for setting in TIMEOUTS:
            _ = connection.exec_driver_sql(setting)
        connection.commit()
        # Each migration commits on its own, as the migration lint reads it:
        # the locks of one migration end before the next one starts.
        context.configure(
            connection=connection, target_metadata=metadata, transaction_per_migration=True
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    write_sql()
else:
    apply()
