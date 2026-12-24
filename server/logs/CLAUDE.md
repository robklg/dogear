# Logs

The log lines of the core server and the assessment worker, and the fault
boundary of a request.

## Requirements

### PRIV-003 No personal details in a log line
The core server and the assessment worker shall write to a log line no text
that a person entered and no message of an exception.
Rationale: the readers are children, and a log leaves the instance more
easily than the database does.

### PRIV-005 No photo kept or passed on
The core server and the assessment worker shall store no photo, write none
to a log, and send it to nobody but the LLM provider. A developer can keep
photos on their own device (PRIV-006).
Rationale: a photo can show a child, a room or a name.

### LOG-001 One line for every request
When the core server or the assessment worker has answered a request, the
component shall write one log line with the ID that the answer carries, the
method, the route, the status and the duration.
Rationale: a person finds what happened to a request by the ID of its
answer.

### LOG-002 One ID for an assessment attempt in both components
When the core server asks the assessment worker for an assessment, the core
server shall send the ID of the attempt, and both components shall write
that ID in the log lines of the attempt.
Rationale: a person follows one attempt from the lines of the core server
to the lines of the worker.

## Decisions

- A log line is one JSON object on standard output, written with the
  standard library. Reason: Kubernetes collects standard output, and the
  format needs no dependency.
- A field of a log line is an ID, a number, a code that is written out in
  the source, or an exception, of which the line holds the classes. Reason:
  the type checker then refuses a name, a title and the text of a summary.
- A log line of a fault holds the classes of the exception and of its
  causes and the places in the code, and leaves out the messages. A line of
  a library holds the text of its message without the values. Reason: a
  message can quote the data that the code failed on.
- The line of a request holds the route and leaves out the path. Reason:
  the path of an unknown route holds what a person typed.
- The core server gives every request an ID of its own. The worker takes
  the ID that the core server sends. Reason: a stranger reaches the core
  server, and only the core server reaches the worker.
