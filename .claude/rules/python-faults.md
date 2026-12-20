---
paths:
  - "server/*/src/**/*.py"
---

# Outcomes, faults and log lines in Python

Goal: a person learns of every fault from one log line, a caller gets a
code, and no log line holds what a reader or a parent wrote.

- An expected outcome is a value: what a person can cause, and an outage of
  another service, is a `Rejected[Code]` that the caller handles or returns.
- A fault raises: a defect, a broken invariant, stored data that cannot be
  read, as in `server/derived/src/dogear_derived/reading.py`. Catch nothing:
  the fault rises to one of two places that write its log line.
  `server/logs/src/dogear_logs/requests.py` answers the request with status
  500 and the code `internal_error`, and
  `server/api/src/dogear_api/background.py` tries the work again later.
- Only a file listed in `server/logs/tests/test_fault_boundaries.py` holds
  an `except` or a `contextlib.suppress`. The adapter of another service is
  listed: it catches the exceptions of its library that mean an outage, by
  name, and returns a `Rejected`:
  `server/adapters/src/dogear_adapters/worker_client.py`. The storage
  adapter lets an error of a unit of work rise (DUR-001).
- A log line is an event name and fields: `logger = get_logger(__name__)`
  of `server/logs/src/dogear_logs/events.py`, then
  `logger.warning("assessment_postponed", summary=summary_id)`. A field is
  an ID, a number, a code written out in the source, or an exception. The
  type checker refuses any other text.
- `warning` is an outcome that the app repairs itself. `error` is one that
  a person repairs, such as an outage that lasts. `exception` is a fault,
  written in the `except` block that handles it.
- The domain, a calculation and a use case write no log line. A use case
  returns what happened, as `assess_next` of
  `server/application/src/dogear_application/assessment.py` does, and its
  caller writes the line.
- A test reads a log line with `line_of` of
  `server/logs/src/dogear_logs/lines.py`: `server/api/tests/test_faults.py`.
