---
paths:
  - "server/{domain,derived,application,adapters,api}/**/*.py"
---

# Python patterns of the core server

Goal: new code has the shape of the reference feature, so a check or a
reader finds each thing where it expects it. Copy the file a pattern names.

- A domain value is a frozen dataclass with slots. An ID is a `NewType`:
  `server/domain/src/dogear_domain/identifiers.py`. A value that passed its
  bounds is a `NewType` from the function that checks them, such as
  `BookTitle` in `server/domain/src/dogear_domain/books.py`.
- A thing with states is a union of one dataclass for each state. Handle it
  with `match`, a `case` for each state and `assert_never` last:
  `server/domain/src/dogear_domain/reading.py`.
- Pydantic models exist at the boundaries only. An endpoint gives plain
  values to a use case and turns the domain value it gets into a model:
  `server/api/src/dogear_api/services/books.py`.
- What a person can cause is returned as `Rejected[Code]`, with the codes
  as a `Literal`. A caller tests `isinstance(result, Rejected)` and returns
  it. `server/api/src/dogear_api/services/problems.py` turns a code into an
  answer; a new code is added there and to `api/openapi.yaml`.
- A fault raises, as in `server/derived/src/dogear_derived/reading.py`. The
  domain, a calculation and a use case catch nothing. The adapter of another
  service turns its outage into a `Rejected`:
  `server/adapters/src/dogear_adapters/worker_client.py`. The storage
  adapter lets an error of PostgreSQL rise (DUR-001).
- The domain and derived calculations are synchronous pure functions of the
  type they need, such as `StoppedReadingSession`. Use cases are `async`.
- Time, random values and new IDs arrive as arguments, or through a port of
  `server/application/src/dogear_application/ports.py`. A port is a
  `Protocol` marked `@runtime_checkable`; its adapter and its fake in
  `server/adapters/src/dogear_adapters/fakes.py` inherit from it.
- Two writes of one fact are resolved by PostgreSQL, with a constraint or a
  row lock: `server/adapters/src/dogear_adapters/postgres/storage.py`. Keep
  no lock, cache or counter in process memory. A read takes no row lock:
  `get` of a reading session holds the row for a transition, so a read gets
  a port method of its own. One that returns many rows is one query.
