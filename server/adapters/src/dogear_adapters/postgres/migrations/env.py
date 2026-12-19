"""Alembic runs this module to apply the migrations to one database."""

from alembic import context
from sqlalchemy import create_engine

from dogear_adapters.postgres.schema import metadata

url = context.config.get_main_option("sqlalchemy.url")
if url is None:
    raise RuntimeError("the migrations need a database URL")

engine = create_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
