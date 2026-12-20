# Derived

Derived values: pure calculations over facts. A calculation takes facts of
the domain as arguments and returns a value. It reads no clock, stores
nothing and is synchronous.

## Requirements

### SES-005 Reading time of a reading session
The core server shall compute the reading time of a reading session that has
stopped as the time between the moment of its start and the moment of its
stop.
Rationale: every derived value that counts time read gets it from one
calculation, and the time zone of a device does not change it.
