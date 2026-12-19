# Adapters

Implementations of the ports: PostgreSQL, the assessment worker over HTTP,
the clock and secrets of the machine, and the in-memory fakes for tests.

## Requirements

### DUR-001 A unit of work is stored as a whole
If a unit of work fails, then the core server shall store nothing of it.
Rationale: facts that belong together, such as a summary and its pending
assessment, never exist in part.

### ACC-003 Passwords are stored as hashes
The core server shall store a password only as an Argon2id hash.
Rationale: a copy of the database does not reveal a password.

### ASM-004 One instance per pending assessment
While one unit of work holds a pending assessment, the core server shall
give that assessment to no other unit of work.
Rationale: two instances of the core server never have one summary assessed
twice.

## Decisions

- A change to the schema is a new file under `postgres/migrations/versions`
  and the same change in `postgres/schema.py`. A contract test compares the
  two.
- The contract tests need a running PostgreSQL. `make test-contract` starts
  it; each test run creates a database of its own on it and removes it.
