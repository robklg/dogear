# Worker

The assessment worker. It answers a request of the worker contract with the
help of an LLM provider, and stores nothing.

## Requirements

### ASM-005 An assessment names its origin
When the assessment worker assesses a summary, the assessment worker shall
answer with the score, the ID of the model that gave it and the version of
the rubric that it used.
Rationale: the core server stores the origin with the score, so scores stay
comparable when a model or a rubric changes.

### ASM-006 No score without a judgement
If the LLM provider gives no usable answer, then the assessment worker shall
answer that it is unavailable and give no score.
Rationale: the core server stores a score as a fact, and tries an assessment
that failed again.

### ASM-007 The LLM provider is chosen explicitly
If its configuration names no known LLM provider, then the assessment worker
shall refuse to start.
Rationale: the fixed provider judges nothing, so it runs only where the
configuration asks for it.

### ASM-011 A refusal is a code
If the assessment worker refuses a request, then the assessment worker shall
answer with the status of the refusal and a `Problem` of the worker contract:
one member, `code`, and no text.
Rationale: a refusal has one form in every component, and the log line of
the core server names the code of a refused request.

## Decisions

- An LLM provider is a class in `providers/` that implements the port in
  `ports.py`. `app.py` chooses one by the name in `DOGEAR_LLM_PROVIDER`.
- The fixed provider gives every summary the same score and calls no model.
  It serves local runs and the tests of the whole app.
- A change to the instructions of a rubric comes with a new version of the
  rubric. Reason: a stored assessment names the rubric that produced it.
