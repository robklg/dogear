# Adapters

Implementations of the ports: PostgreSQL, the assessment worker over HTTP (summaries and book recognitions),
the book catalogue, the clock and secrets of the machine, and the in-memory
fakes for tests.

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

### BOOK-004 An outage of the catalogue is told
If the catalogue gives no usable list of books within 10 seconds, then the
core server shall answer a search with status 503 and the code
`book_catalogue_unavailable`.
Rationale: a person who knows that the search does not work adds the book by
hand.

### PRIV-004 The catalogue learns the search and nothing else
The core server shall send to a catalogue, the fallback catalogue included, only
the text, the language, the author and the page of a search, identifiers that
the catalogue gave and the key of the instance for that catalogue, and shall
give the browser no address of a catalogue.
Rationale: the readers are children, and the catalogue is a service outside
the instance.

### BOOK-007 Language codes in the database
The database shall refuse a language of a book or of an account that is not two
lower-case letters.
Rationale: a row written outside the core server cannot bring back a second code
for one language.

### MIG-001 The migrations build the declared schema
The migrations shall build, on an empty database and in one line of
revisions, the schema that `postgres/schema.py` declares.
Rationale: a query is checked against the declared schema, and a new
instance starts on an empty database.

### MIG-002 A migration keeps what is stored
The migrations shall remove no stored data and shall hold no long lock on a
table.
Rationale: an instance is upgraded while its household uses it, and a fact
that is lost cannot be derived again.

## Decisions

- A change to the schema is a new file under `postgres/migrations/versions`
  and the same change in `postgres/schema.py`.
- A migration has no downgrade, and a migration on `main` stays as it is. A
  mistake is repaired by the next migration. Reason: a downgrade removes
  what was stored since the upgrade, and an instance applies a migration
  once.
- The contract tests need a running PostgreSQL. `make test-contract` starts
  it; each test run creates a database of its own on it and removes it.
