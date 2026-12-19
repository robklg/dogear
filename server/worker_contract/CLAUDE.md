# Worker contract

The messages between the core server and the assessment worker.

## Requirements

### PRIV-002 No reader identity towards the worker
The worker contract shall carry no field that identifies a reader, an
account or a household.
Rationale: a request to the worker ends in a request to an LLM provider
outside the instance.
