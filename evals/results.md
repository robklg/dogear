# Results of the evaluation

Measurements of one full run, on 2026-12-23, with the texts, cases,
instructions and code of commit `eef3b46`. A later run is compared with these.

## Chosen setting

| Step | Model | Effort | Order |
|---|---|---|---|
| Notes on a reading session | `claude-haiku-5-5` | medium | first |
| Check of the summary | `claude-sonnet-5-6` | medium | with the notes of its session |

The decision rule of `CLAUDE.md` chose it.

**Fallback if it proves poor or too dear in use:**

- Dearer: `claude-sonnet-5-6` for both steps had the same scores, at twice the
  cost per reading session.
- Cheaper: `claude-haiku-5-5` for the check, without notes on the current
  session, costs a seventh. It had one false accusation and one needless
  question.

## Scores

Three repetitions of 16 summaries, 12 of them with one planted fault. A case
counts when two repetitions say so. Waiting time is that of the check, as notes
run in the background. Cost is per reading session, notes and check.

| Notes → check | Faults found | Falsely accused | Needless questions | Wait median / slowest | Cost |
|---|---|---|---|---|---|
| Haiku → Sonnet | 12 of 12 | 0 | 0 | 4 s / 7 s | $0.018 |
| Sonnet → Sonnet | 12 of 12 | 0 | 0 | 5 s / 7 s | $0.040 |
| Opus → Opus | 12 of 12 | 0 | 2 | 4 s / 8 s | $0.070 |
| Haiku → Opus | 12 of 12 | 0 | 5 | 5 s / 9 s | $0.033 |
| Haiku → Haiku | 12 of 12 | 4 | 4 | 8 s / 15 s | $0.003 |
| Sonnet, check-first | 12 of 12 | 0 | 1 | 4 s / 7 s | $0.038 |
| Opus, check-first | 12 of 12 | 0 | 2 | 4 s / 8 s | $0.068 |
| Haiku, check-first | 12 of 12 | 1 | 1 | 7 s / 14 s | $0.003 |

"Check-first" is a check without notes on the current session.

- The judge, `claude-fable-5-2` at low effort, was right on 12 of 12 pairs.
- The notes of Haiku held 50 of 58 essential points, Sonnet 56, Opus 57.
- The chosen setting without the key points of the earlier session found 12 of
  12, accused nobody and asked one needless question.
- Its questions were in the right language in each mode, 12 of 12.
- Each request got an answer, and each quote was in its text.
- The run cost $11.88.

## What the results do not show

- Each configuration found each fault, so the set does not rank how well the
  models understand. Needless questions and waiting time made the choice.
- The cases barely depend on the first session, so they do not show what the
  earlier key points are worth.
- One run, 16 summaries that a model wrote in the way a child writes, and
  public domain or newly written texts: a first choice, not a proof.

## Running it again

`make eval` runs every configuration. A changed model, effort or instruction
belongs in a new run. The raw answers of a run are in `.work/evals/<run>/`,
which git does not hold; `RUN=<run>` reuses each answer whose request is
unchanged.
