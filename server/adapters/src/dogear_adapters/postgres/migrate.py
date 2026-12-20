"""Apply the migrations to a database: ``python -m dogear_adapters.postgres.migrate``."""

import os

from alembic import command
from alembic.config import Config

DATABASE_URL_VARIABLE = "DOGEAR_DATABASE_URL"
SCRIPT_LOCATION = "dogear_adapters.postgres:migrations"


def migration_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", SCRIPT_LOCATION)
    # Alembic reads a percent sign as the start of an interpolation.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def upgrade(database_url: str) -> None:
    command.upgrade(migration_config(database_url), "head")


if __name__ == "__main__":
    upgrade(os.environ[DATABASE_URL_VARIABLE])
