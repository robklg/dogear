# Adapters

Implementations of the ports: PostgreSQL, the assessment worker over HTTP (assessments and book recognitions),
the book catalogue, the dictionary, the clock and secrets of the machine, and
the in-memory fakes for tests.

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
Rationale: two instances of the core server never have one reading session
assessed twice.

### BOOK-004 An outage of the catalogue is told
If the catalogue gives no usable list of books within 10 seconds, then the
core server shall answer a search with status 503 and the code
`book_catalogue_unavailable`.
Rationale: a person who knows that the search does not work adds the book by
hand.

### BOOK-008 A search in one language
Where a search names a language, the core server shall answer only with
candidates in that language.
Rationale: a reader reads a book in one language, and its title, page count and
cover differ per language.

### BOOK-009 A search for one author
Where a search names an author, the core server shall answer only with books of
that author that the catalogue finds.
Rationale: a common title gives many books, and the author tells them apart.

### BOOK-013 A search the catalogue cannot answer goes to the fallback
When the catalogue finds nothing for a page of a search, the core server shall
answer that page from the fallback catalogue, where the instance has one.
Rationale: one catalogue does not hold every book.

### BOOK-015 An edition is named
Where the catalogue names them, the core server shall give each candidate the
publisher and the year of its edition.
Rationale: editions of one work share a title, and a person tells them apart
by publisher and year.

### PRIV-004 The catalogue learns the search and nothing else
The core server shall send to a catalogue, the fallback catalogue included, only
the text, the language, the author and the page of a search, identifiers that
the catalogue gave and the key of the instance for that catalogue, and shall
give the browser no address of a catalogue.
Rationale: the readers are children, and the catalogue is a service outside
the instance.

### PRIV-010 The dictionary learns words and their language only
The core server shall send to a dictionary only unknown words of at most four
words and without a digit, the language of their book, base forms that the
dictionary named, and the contact of the instance where it has one.
Rationale: the readers are children, and the dictionary is a service outside
the instance. A longer text can be a sentence of a book or of a reader.

### BOOK-007 Language codes in the database
The database shall refuse a language of a book or of an account that is not two
lower-case letters.
Rationale: a row written outside the core server cannot bring back a second code
for one language.

### BOOK-019 A book belongs to who read in it
The migrations shall make a book one of every account that holds a reading
session in it.
Rationale: a parent who read in a book of a reader keeps that reading, and no
book is without an account.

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
