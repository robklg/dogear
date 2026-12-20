---
paths:
  - "api/openapi.yaml"
  - "server/**/*.py"
  - "web/src/**/*.{ts,tsx}"
---

# The path of a feature through the layers

Goal: a feature is built from the HTTP contract inward and out to the
screen, one failing test at a time, so each layer is checked against the
one before it. The reference feature is a book. Take the steps in order and
leave out a step that the feature does not need.

1. Contract: the operation in `api/openapi.yaml`, then `make generate`.
2. Domain: a fact and its rules in `server/domain/src/dogear_domain/books.py`,
   the requirement in `server/domain/CLAUDE.md`. A value computed from facts
   is a derived calculation: `server/derived/src/dogear_derived/reading.py`.
3. Use case and port: `server/application/src/dogear_application/books.py`
   and `server/application/src/dogear_application/ports.py`, tested on the
   fakes as in `server/application/tests/test_books.py`.
4. Adapters: the port on PostgreSQL in
   `server/adapters/src/dogear_adapters/postgres/storage.py`, with its
   tables and a migration, and the fake in
   `server/adapters/src/dogear_adapters/fakes.py`. One suite runs on both:
   `server/adapters/tests/contract/test_storage_contract.py`.
5. Endpoint: a method in `server/api/src/dogear_api/services/books.py`,
   wired in `server/api/src/dogear_api/composition.py` and tested as in
   `server/api/tests/test_reading_api.py`.
6. API module: a function in `web/src/api/index.ts`.
7. Logic: `web/src/logic/books.ts`, on the fake core server of
   `web/src/test/fakes.ts`.
8. Screen: `web/src/components/BooksScreen.tsx`.

Protected paths, where the person is asked before an edit: the domain of
step 2, all of step 4, and `web/src/test/fakes.ts` of step 7. A derived
value adds no fact and no migration. It needs step 4 when it reads facts
that no port method returns yet.
