# Domain

Facts and the rules that hold for them, as immutable values and pure
functions.

## Requirements

### SES-001 States of a reading session
The core server shall move a reading session through its states in one
order: reading, awaiting summary, completed.
Rationale: reading time and the summary are facts, and a fact is recorded
once.

### SES-002 Moments in order
If a reading session would stop before it started, or its summary would be
written before the stop, then the core server shall refuse the moment.
Rationale: the device of the reader records the moments, its clock can be
wrong, and derived values need a reading time of zero or more.

### SES-003 A repeated request
When a stop or a summary is repeated with the same content, the core server
shall answer with the recorded state.
Rationale: the browser app repeats a request until the core server confirms
it, so a lost answer neither loses nor duplicates a fact.

### SUM-001 Bounds of a summary
The core server shall refuse a summary that is blank or longer than 4000
characters.
Rationale: an assessment needs text to judge, and a bound keeps the cost of
one assessment predictable.

### BOOK-001 Bounds of a book
The core server shall refuse a book whose title is blank or longer than 200
characters, whose author is longer than 200 characters, or whose page count
lies outside 1 to 100000.
Rationale: a reader finds a book by its title, and statistics divide by the
page count.

### BOOK-002 Language of a book
The core server shall record the language of every book as an ISO 639 code.
Rationale: reading progress is followed per language.

### ASM-001 Origin of an assessment
The core server shall record with every assessment the model and the rubric
version that produced it.
Rationale: scores stay comparable when prompts or models change.
