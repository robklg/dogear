"""The SQL of each migration, written without a database.

``python -m dogear_adapters.postgres.migration_sql <directory>`` writes one
file for each migration, with the name of the file of the migration. The
migration lint of ``make lint`` reads these files.
"""

import io
import re
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from dogear_adapters.postgres.migrate import SCRIPT_LOCATION

# Alembic creates the table in which it keeps the revision of a database. Its
# shape is Alembic's, so the migration lint does not read it.
REVISION_TABLE = re.compile(
    r"^CREATE TABLE alembic_version \(.*?^\);\n\n", re.DOTALL | re.MULTILINE
)


def migration_sql() -> dict[str, str]:
    """Return the SQL of each migration by the name of its file, the oldest first."""
    config = Config()
    config.set_main_option("script_location", SCRIPT_LOCATION)
    sql: dict[str, str] = {}
    for migration in reversed(list(ScriptDirectory.from_config(config).walk_revisions())):
        before = migration.down_revision
        if before is not None and not isinstance(before, str):
            raise RuntimeError(f"{migration.path} follows more than one migration")
        config.output_buffer = io.StringIO()
        command.upgrade(config, f"{before or 'base'}:{migration.revision}", sql=True)
        sql[Path(migration.path).stem] = REVISION_TABLE.sub("", config.output_buffer.getvalue())
    return sql


def write_migration_sql(directory: Path) -> None:
    for name, sql in migration_sql().items():
        _ = (directory / f"{name}.sql").write_text(sql, encoding="utf-8")


if __name__ == "__main__":
    write_migration_sql(Path(sys.argv[1]))
