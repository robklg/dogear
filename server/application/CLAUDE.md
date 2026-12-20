# Application

The use cases of the core server and the ports they need.

## Requirements

### ACC-001 One answer to wrong credentials
If the name or the password of a sign-in is wrong, then the core server
shall refuse it with one code for both.
Rationale: a different answer would tell a stranger which names exist.

### ACC-002 End of a sign-in
The core server shall end a sign-in on sign-out, and 90 days after it
started.
Rationale: a device that is lost or shared does not stay signed in forever.

### SES-004 A reading session belongs to its reader
If an account asks for a reading session of another account, then the core
server shall answer as for a reading session that does not exist.
Rationale: an identifier of a reading session gives no access to it.

### ASM-002 Every summary gets its assessment
When a summary is stored, the core server shall make its assessment pending
in the same unit of work.
Rationale: a failure between the two would leave a summary that is never
assessed.

### ASM-003 A failed assessment is tried again
If the assessment worker gives no usable answer, then the core server shall
keep the assessment pending and try again after a wait that grows.
Rationale: an outage of the worker or the LLM provider loses no assessment
and does not flood the worker when it returns.

### ASM-008 An attempt is counted before it is made
When the core server takes a pending assessment, the core server shall count
the attempt and make the assessment due after a wait that is longer than an
attempt may take, before it asks the assessment worker.
Rationale: an attempt that ends in a fault, or with the process, is tried
again later and holds up no other assessment, and no second instance makes
the same attempt meanwhile.

### SYS-001 No request for a core server without its database
While the database gives no answer, the core server shall answer a request
for its readiness with status 503 and the code `database_unreachable`.
Rationale: Kubernetes sends requests only to an instance that can serve
them, and restarts none for an outage that a restart does not repair.
