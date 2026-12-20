"""The rule set of the migration lint. Its reasons are in the comments of the file."""

import tomllib
from pathlib import Path

import pytest

RULE_SET = Path(__file__).parents[3] / ".squawk.toml"


@pytest.mark.requirement("MIG-002")
def test_the_migration_lint_reads_every_migration_with_every_rule_but_one() -> None:
    """A rule or a migration that is left out is a decision of the maintainer, made here too."""
    rule_set = tomllib.loads(RULE_SET.read_text(encoding="utf-8"))

    assert rule_set == {"pg_version": "18.0", "excluded_rules": ["prefer-bigint-over-int"]}
