# Evaluation

Known texts with known answers. `texts/` chooses the model and order of the
steps that check a summary; `stories/` (`make eval SET=memory`) what the check
knows of earlier reading sessions, and, cut into pages (`SET=breaks`), whether a
text runs on. `make eval` takes `ANTHROPIC_API_KEY` from the shell and costs
money, so `make check` leaves it out.

## Requirements

### EVAL-001 A run keeps within its bound
If the next request could take the cost of a run above its bound, then the
evaluation shall stop and report the results that it has.
Rationale: every request costs money, and a loop or a long answer must not
cost more than the person allowed.

### EVAL-002 No answer is not a wrong answer
If a request gives no usable answer, then the evaluation shall report it apart
from the scores.
Rationale: an outage or a broken format says nothing about what a model
understood.

### EVAL-003 The rule decides
The evaluation shall choose a configuration by the decision rule alone.
Rationale: a rule that is fixed before the results are known cannot be bent to
a favourite.

### EVAL-004 A photo of a real page leaves no trace
The evaluation shall read photos of real pages from the directory that the
person names, and report counts, without a word of a page, a title or the name
of a file.
Rationale: the pages are of real books, and the repository is public.

### EVAL-005 A turned photo is compared with the upright one
When the evaluation reads a turned photo, the evaluation shall compare its text
with the upright reading of the same photo, and report how many words stand in
the same order.
Rationale: no key of the full text exists, and the number of words does not show
lines that changed places.

## Decisions

- Decision rule of `stories/`: the set is valid when the memory "none" finds at
  least two faults fewer than the best. A memory takes part when it finds 70 %
  of the faults and calls at most one faultless summary wrong. Among those, the
  most faults found win. A difference of one is a tie, decided by supported
  questions about a reason, a feeling or a link, then by cost late in a long
  book. A remark finds a fault only by knowing the truth.
- Decision rule of `texts/`: a configuration finds at least 70 % of the
  planted mistakes and missing events. Among those, fewer false accusations
  win. A difference of one case is a tie, decided by needless questions, then
  waiting time, then cost.
- `*_decision.py` states the rule for `SET=breaks`, `questions`, `words`,
  `underlines` and `pages`.
- The other choices need two complete repetitions. A configuration takes part
  with two answers or more on nine cases in ten, and is compared on the cases
  that all of those answered.
- The rule and the cases stay unchanged once a full run has used them.
- Notes, breaks, questions, words, underlines and pages use the worker's
  instructions.
- Sonnet 5.6 writes the story notes and checks the summary. `results.md`
  holds measurements and fallbacks.
- A text is in the public domain or written for this set, and names no title
  and no real person.
