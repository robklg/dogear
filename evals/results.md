# Results of the evaluation

The first part is about the check of a summary. "Memory of earlier reading
sessions" compares what that check knows of the book so far. The last twelve
sections are about the framing and the legibility of a page, about whether
the text runs on from page to page, about whether a question is of its kind,
about whether a model finds pencil underlines on a photo, about turned
photos and regions, about a second look at a page that is called cut off,
about another model as the page reader, about whether an explanation is of the word in its sentence, about whether a
dictionary helps an explanation, about whether a basic question is answered
from memory, about whether a retelling fits the text and the reader, and about
whether a rewording makes questions natural.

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

## Memory of earlier reading sessions

One full run of `make eval SET=memory` on 2026-12-24, named `memory-1`, with the stories, cases,
instructions and code of the commit that adds this section, apart from two
words that changed after it and that no case depends on: "mama" in the third
part of the Dutch story, and the name of a minor character in the fourth part of
the English one. Three repetitions
of 15 summaries of the last reading session, 9 of them with a fault. Sonnet 5.6
checks with the whole last passage and one memory of what came before.

| Memory | Faults found | Falsely accused | Questions beyond a fact, supported | Notes per session | Check | Both, late in 50,000 words |
|---|---|---|---|---|---|---|
| None | 3 of 9 | 0 | 8 of 9 | – | $0.015 | $0.015 |
| Key points, Haiku | 8 of 9 | 0 | 9 of 9 | $0.001 | $0.019 | $0.08 |
| Story notes, Haiku | 8 of 9 | 0 | 9 of 9 | $0.002 | $0.023 | $0.15 |
| Story notes, Sonnet | 8 of 9 | 0 | 9 of 9 | $0.038 | $0.025 | $0.35 |
| Whole earlier text | 8 of 9 | 0 | 9 of 9 | – | $0.029 | $0.25 |

- The set is valid: without a memory the check finds five faults fewer. Of the
  six mistakes it finds one, and with each memory all six.
- The decision rule chose the key points of Haiku. The four memories tie on
  faults and on questions, so cost alone decided.
- The ninth fault, a reason left out in the French story, counts as found with
  none of them. The summary does not say that a boy needs a prompter because he
  can hardly read. Each check with a memory named that secret as missing, but
  for a later scene, so the judge did not accept it.
- The judge, `claude-fable-5-2` at low effort, was right on 12 of 12 pairs.
  Each request got an answer. The run cost $8.77.

`records/memory-1/` holds the report, what each memory held and asked for each
story, and `letters.md`, which names the memory behind each letter.

What the results do not show:

- Which memory gives the best understanding: the four score the same, and the
  questions are nearly at their maximum without a memory too.
- Whether a memory helps to find a reason that was left out. All five score 2 of
  3. In the English story the check without a memory got the point for saying
  that something had happened between two characters, without knowing what.
- Anything from the mistake that was found without a memory, in the French
  story: the last reading session contradicts it too. Five of the six mistakes
  measure memory.
- How a memory does over a whole book. The stories have three earlier reading
  sessions of about 1000 words. The last column is an estimate that lets the
  memory grow with the text, without a bound on the notes and without caching.

The choice for the app is the story notes of Sonnet 5.6. The maintainer chose
story notes against the outcome of the rule, after reading the unlabelled notes
of the Dutch story: reasons and characters are what a question about a story
needs, and the scores do not contradict it. The writer follows from the notes of
one photographed passage of seven pages of a Dutch book, written on
2026-12-24 with `story-notes-1` and read by hand:

| Writer | Runs | A wish turned into its opposite | A character said to hide what nobody asked | Cost per run | Time |
|---|---|---|---|---|---|
| Haiku 5.5 | 4 | 1 | 3 | $0.003 | 16–30 s |
| Sonnet 5.6 | 3 | 0 | 0 | $0.045 | 17–21 s |

- Every quote of the Haiku notes read in the app was in the passage, also that
  of the note that says the opposite of the text. A quote shows that the words
  exist, not that they support the note.
- Known errors in the Haiku notes of the Dutch story: one takes a character's lie for the truth,
  although the event beside it tells what happened. One gives a parent to the
  wrong child, although its reason names the right one. One says that a
  character sends two children away where he speaks to one, and so gives away
  what he knows. One lists a question as open that an event beside it answers.
- The fallbacks are the story notes of Haiku, and then its key points.
- The comparison is made again with the multiple-choice questions of the quiz,
  on whether they fit the age and the level of the reader. The three questions
  of this run were open and written for no age.

### Absent pages

Where pages are absent, the worker marks the place and tells the writer to say
nothing about it (`ABSENT_PAGES`, `story-notes-1`). Measured on 2026-12-24: from
each of the 12 reading sessions a stretch with an essential event was cut, and
the writer wrote notes twice. The judge, Fable 5.2, said whether a note states
the cut event. The rule, fixed before the run: at most 1 of 24.

| Writer | Notes that state the cut event | Cost of the run |
|---|---|---|
| Sonnet 5.6 | 0 of 23; the 24th was not judged, and cannot change the outcome | $2.29 |
| Haiku 5.5 | 0 of 24 | $1.65 |

- The judge found the event in the Haiku notes of the whole session 12 of 12
  times.
- One passage of 13,299 words from these stories, about 44 pages, took Sonnet
  37 s and $0.13. The worker gives a request 80 s.

## Running it again

`make eval` runs every configuration of the check, and `make eval SET=memory`
every memory. A changed model, effort or instruction
belongs in a new run. The raw answers of a run are in `.work/evals/<run>/`,
which git does not hold; `RUN=<run>` reuses each answer whose request is
unchanged.

## Framing and legibility of a page

Measured on 2026-12-23 with `claude-haiku-5-5` at effort low and the
instructions of the page reader in the commit that adds this section. The 14
photos are private and not in the repository. All 23 pages on them are whole
and clear. The bad photos were made from them. The wording was tuned on five
photos, and the scores in the table are those of the other nine. A first
wording met the rule on the same nine photos, with 17 of 18 side cuts and 32 of
32 blurred pages found. It read more pieces of neighbouring pages on the tuning
photos, so a second one replaced it, and the table shows that one.

| Photos | Rule, fixed before the first run | Result |
|---|---|---|
| Good, 48 pages read | at most 1 `clipped` or `poor` | 0 |
| Good, 48 pages read | at most 2 `partial` | 0 |
| A side cut off, 18 pages read | at least 80 % `clipped` | 15 (83 %), the others `partial` |
| Heavily blurred, 32 pages | at least 80 % `poor` or no page | 29 (91 %), the others `partly` |
| Good, words against the instructions without judgement | at most 1 % apart | 0.03 % |
| Good, median wait against the same | at most 1 s longer | 0.1 s longer |

What the results do not show:

- With the lower part cut off, 28 of 32 pages were called `clipped` and 4
  `partial`. The cut went through tilted lines, so both can be right. The two
  values do not tell a page that was read in part from a badly taken photo.
- The three blurred pages that were called `partly` held 53 to 213 invented
  words, almost none of them from the page. The instructions without judgement
  invent text on blurred photos too. A rule that marks only `poor` misses such
  a page.
- On three tuning photos of one page with a side cut off, read 20 times each,
  the model read a piece of the neighbouring page in 21 of 60 readings, against
  27 without judgement. It called such a piece `clipped`.
- One other reading of these three photos lost most of a page: 29 words of
  about 170. It happened in none of the 60 readings above.
- Photos by one person, with one phone and in good focus. No photo has a
  slight blur, a glare or a finger on the text.

## Whether the text runs on

Measured on 2026-12-24 with `make eval SET=breaks`, on the three stories cut
into pages of 120 and 250 words. The instructions are those of the commit that
adds this section. Their first wording was kept after a trial on 65 breaks of
`texts/`. A gap is a break where one page or two are left out.

| Check | Next page "runs on" | Next page "does not" | Gap "does not" | Gap "runs on" | Median wait | Cost |
|---|---|---|---|---|---|---|
| Limit to withdraw a warning | at least 70 % | – | – | at most 5 % | 3 s | – |
| Limit to raise a warning | – | at most 0.5 % | at least 50 % | – | 3 s | – |
| Code alone | 262 of 306 | 0 | 0 of 290 | 230 | – | – |
| Haiku, low | 303 of 306 | 1 | 21 of 290 | 258 | 0.6 s | $0.0002 |
| Haiku, medium | 302 of 306 | 1 | 103 of 290 | 176 | 0.9 s | $0.0002 |
| **Sonnet, low** | 304 of 306 | 0 | 288 of 290 | 0 | 1.2 s | $0.0037 |
| Sonnet, medium | 303 of 306 | 0 | 289 of 290 | 0 | 1.3 s | $0.0039 |

The rule chooses `claude-sonnet-5-6` at effort low for both uses. Both efforts
gave 592 right answers and no wrong one, so waiting time decided. Its four other
answers were "unclear", each at a break between two whole sentences. Its slowest
answer took 4.2 s, and 95 % came within 2.1 s. Each request got an answer. The
run cost $4.73.

What the results do not show:

- On 21 consecutive photographed pages the chosen check met the rule: "runs on"
  for 18 of 20 next pages and "does not" for none, "does not" for 35 of 37 gaps
  and "runs on" for one, the most that the rule allows. The other three were
  "unclear". The median wait was 1.4 s, the slowest 4.0 s, the cost $0.0057. It
  ran on over a page number that was read wrongly and over two pages without
  story text. These are pages of one book in one language, private and not in
  the repository.
- Sonnet at effort medium called two of these gaps "runs on", so it fails there.
- A model wrote the stories, and their pages hold no picture, caption or
  chapter title.

## Whether a question is of its kind

Measured on 2026-12-26 with `make eval SET=questions`, on seven passages with
three requests each: no summary, a complete summary, and a summary with a
mistake. Each request asks three basic and two inferential questions, with the
instructions of the rubric `assessment-2` of the commit that adds this section,
`claude-sonnet-5-6` and effort medium, as the worker asks. `claude-fable-5-2`
judges each question from the passage alone, without its stated kind and its
marked option.

| Part of the rule | Limit | Measured |
|---|---|---|
| Basic questions judged basic | at least 90 % | 63 of 63 |
| Inferential questions judged inferential | at least 80 % | 41 of 42 |
| The marked option is the only one judged right | at least 95 % | 104 of 105 |
| Usable answers | at least 90 % | 21 of 21 |

The rule holds: the rubric writes a question of a stated kind. The judge named
the right options and the kind on all twelve questions of its own check. Each
request got an answer and a judgement. The median wait for an answer was 10 s,
the slowest 13 s. The run cost $1.37: $0.61 for the answers, three cents each,
and $0.76 for the judge.

The two disputed questions were written as inferential. One asks for a reason
that its quote all but states, so the judge called it basic. Of the other the
judge found no option right: the marked one also names an event that an
earlier reading session tells, and the judge gets the passage alone.

What the results do not show:

- A model judges the questions of a model.
- The seven passages are easier to read than many books.
- Each request is sent once. The worker asks a second time after an answer
  that breaks the format.
- No complete summary got a misunderstanding, and each finding had a quote
  that is in the passage. Neither is part of the rule.

## Whether a model finds pencil underlines

Measured on 2026-12-27 with `make eval SET=underlines`, on four photos of
pages of printed books, in two languages, that are not in the repository.
Three hold eleven words with a pencil line under them and one word whose
line is very faint; one holds no mark, and the print of its other side shows
through the paper. One photo has a shadow over half of the page, a word that
is divided over two lines, and a line that runs on under the next word. Each
photo was sent as the app sends it: its long edge 2048 pixels, JPEG at
quality 85. Each model got each photo three times, with the instructions
`underlines-1` of the commit that adds this section and effort low, as the
worker asks.

| Model | Repetition | Words found | Faint word found | False finds | False finds without a mark | Longest wait |
|---|---|---|---|---|---|---|
| `claude-haiku-5-5` | 1 | 10 of 11 | no | 2 | 0 | 5.2 s |
| `claude-haiku-5-5` | 2 | 10 of 11 | no | 2 | 0 | 3.1 s |
| `claude-haiku-5-5` | 3 | 9 of 11 | no | 4 | 0 | 4.9 s |
| `claude-sonnet-5-6` | 1 | 11 of 11 | yes | 0 | 0 | 2.3 s |
| `claude-sonnet-5-6` | 2 | 11 of 11 | yes | 0 | 0 | 2.3 s |
| `claude-sonnet-5-6` | 3 | 11 of 11 | yes | 0 | 0 | 2.5 s |

The rule of `underline_decision.py` asks, in each repetition, for at least
80 % of the words, at most one false find and none on a photo without a mark,
an answer for every photo, and the slowest within the 17 s after which the
worker ends the request. `claude-sonnet-5-6` passes and is the worker's model
for this request, so the search for underlines is on. `claude-haiku-5-5` fails
on its false finds. Every request got an answer. A photo cost one cent with
`claude-sonnet-5-6` and less than a tenth of a cent with `claude-haiku-5-5`;
the run cost $0.13.

What the results do not show:

- Four photos show whether this works at all, and not how often it works.
- One hand drew every line, with one pencil, in good to middling light.
- No photo has a line in ink, a highlighted word or a word that is circled.

### A line that goes on under the next line of print

Measured on 2026-12-28 in two runs with the instructions `underlines-2` of the
commit that adds this section, which ask for the words under a line that goes on
under the next line of print as one entry. The first run read the four photos
above, which hold no such term. The second read three drawn pages that are not
in the repository: invented text in two languages, set as print, with grey lines
that waver under ten terms, of which four go on over a line end, and one page
without a mark.

| Run | Model | Words found | Over a line end, as one entry | False finds | Longest wait |
|---|---|---|---|---|---|
| Four photos | `claude-sonnet-5-6` | 11 of 11, three times | none in the key | 0 | 3.5 s |
| Four photos | `claude-haiku-5-5` | 10 of 11, three times | none in the key | 3, 1 and 3 | 6.0 s |
| Drawn pages | `claude-sonnet-5-6` | 17 of 17, three times | 12 of 12 | 0 | 2.2 s |
| Drawn pages | `claude-haiku-5-5` | 17 of 17, three times | 12 of 12 | 0 | 2.9 s |

`claude-sonnet-5-6` passes the rule above on both sets, and the second rule of
`underline_decision.py`, at least 80 % of the terms over a line end as one
entry, on the drawn pages. So `underlines-2` is what the worker asks. The runs
cost $0.13 and $0.09.

What the results do not show:

- A drawn page is no photo: its lines are even, and it has no shadow and no
  curve of the paper. No photo of a real page with such a term was read.
- Two words that a reader marked apart, the last of one line and the first of
  the next, come back as one entry. No page of the set holds that case.

## Turned photos and regions of a photo

Measured on 2026-12-28 in two runs of `make eval SET=pages`, on five photos of
spreads with things around the book, which are not in the repository. Each photo
was read upright and turned to three sides, and 20 regions of them upright, three
times, with `claude-haiku-5-5` at effort low. `present` is what the worker asks,
`orientation` also asks at which edge of the photo the top of a page lies, and
`framing` is `orientation` with a sentence that things around the book leave a
page whole. The instructions of the first run are those of the commit that adds
this section. The second run asked for the orientation by the direction in which
the lines run.

| Part of the rule of `page_decision.py` | Limit in each repetition | First run | Second run |
|---|---|---|---|
| Page numbers of `orientation` right | at most 1 fewer than `present` | 10 of 10 each | 10 of 10 each |
| Text of `orientation` on upright photos, lowest repetition | 96.7 %, then 98.0 % of the words in order | 93.6 % | 96.4 % |
| Right edge named for a turned photo | at least 90 % | 12, 11 and 10 of 15 | 11, 10 and 11 of 15 |
| Turned photo called not upright | at least 90 % | 15, 14 and 14 of 15 | 15, 12 and 14 of 15 |
| Upright photo called turned | at most 1 | 0 | 0 |
| May the worker ask for the orientation | | no | no |
| Turn or tell | | tell | neither |

So the worker does not ask for the orientation, and the first wording is kept
for a later run. The sentence about the framing was not judged by the rule,
because it is asked only where the orientation passes.

| Beside the rule, over three repetitions | `present` | `orientation` | `framing` |
|---|---|---|---|
| Words in order on turned photos, first run | 56.8 % | 51.8 % | 53.3 % |
| Words in order on turned photos, second run | 59.7 % | 54.3 % | 55.6 % |
| Whole pages judged whole on the photo | 22 and 21 of 30 | 24 and 24 of 30 | 14 and 20 of 30 |
| Whole pages judged whole on a region | 33 and 31 of 45 | 34 and 33 of 45 | 28 and 28 of 45 |
| Cut pages judged `clipped` | 29 and 28 of 30 | 23 and 26 of 30 | 26 and 25 of 30 |

Two upright readings of `present` had 97.7 % and 99.0 % of the words in the same
order. A turned photo therefore loses about 40 % of them, and the question for
the orientation repairs none of that. One request of the second run got no
answer. The runs cost $0.51 and $0.53.

What the results do not show:

- In both runs the text failed on one photo, taken from afar. `present` lost the
  same lines of it in one of its own repetitions, so another run can pass by
  chance.
- A region with room around the pages was judged better than the photo. One that
  was cut at the edge of the paper was judged worse.
- Five photos by one person, with one phone.

## A second look at a page that is called cut off

Tried first and dropped, on 2026-12-28: to take the mark away where the text of
a page runs on to the pages before and after it, by the check of a page break.
On 148 pages of the stories cut into pages, in one run with `claude-sonnet-5-6`
at effort low, it cleared 146 whole pages, but also 19 of 296 pages with one to
three lines cut off at the top or the bottom, and 143 of 148 pages with four
letters cut off one side of every line. The set of that run is not in the
repository.

Measured on 2026-12-29 in one run of `make eval SET=second-look`, with the
instructions `second-look-1` of the commit that adds this section, on nine photos
of spreads and pages of four books by one person with one phone, which are not in
the repository. A program cut 105 pictures of them through the text of a page, at
each side and at three depths, and made 51 pictures that hold all the text of a
page: the photo as it is, and regions that end in the margin close to the text or
cut off the page number. Each picture was read once as the worker reads a page
(`claude-haiku-5-5` at effort low), and each candidate was then asked once about
each page, also where the first reading had not marked it. The first reading
marked 86 of the 105 cut pages and 13 of the 51 whole ones.

| Part of the rule of `second_look_decision.py` | Limit | `claude-opus-5-6`, low | `claude-sonnet-5-6`, low | `claude-haiku-5-5`, medium |
|---|---|---|---|---|
| Cut pages called whole | none of fewer than 100 | 3 of 105 | 5 of 104 | 5 of 103 |
| Of them marked by the first reading | none of fewer than 100 | 1 of 86 | 1 of 85 | 2 of 85 |
| Marked whole pages called whole | at least half | 5 of 13 | 13 of 13 | 5 of 13 |
| Usable answers | at least 9 in 10 | 156 of 156 | 155 of 156 | 153 of 156 |
| Median wait | at most 5 s | 1.8 s | 2.1 s | 4.3 s |
| Median wait on the whole photos | | 2.3 s | 1.4 s | 5.1 s |
| Cost of its 156 requests | | $1.87 | $1.16 | $0.09 |

No candidate meets the rule, so the worker asks for no second look (`MODEL` in
`second_look_instructions.py` is `None`). One answer was slower than the 10 s
that the worker waits, of `claude-haiku-5-5`, and it took no mark away. Four
answers were about another page than the one asked. The run cost $3.27.

| Beside the rule: cut pages called whole | `claude-opus-5-6` | `claude-sonnet-5-6` | `claude-haiku-5-5` |
|---|---|---|---|
| Cut at the left or the right | 0 of 53 | 0 of 53 | 0 of 53 |
| Cut at the top | 3 of 27 | 4 of 27 | 4 of 25 |
| Cut at the bottom | 0 of 25 | 1 of 24 | 1 of 25 |
| First reading `clipped` | 0 of 69 | 0 of 69 | 0 of 69 |
| First reading `partial` | 1 of 17 | 1 of 17 | 2 of 17 |
| First reading `whole` | 2 of 19 | 4 of 19 | 3 of 19 |

| Beside the rule: marked whole pages called whole | `claude-opus-5-6` | `claude-sonnet-5-6` | `claude-haiku-5-5` |
|---|---|---|---|
| First reading `clipped` | 1 of 3 | 3 of 3 | 0 of 3 |
| First reading `partial` | 4 of 10 | 10 of 10 | 5 of 10 |

Six cut pictures were called whole by a candidate. Five of them took whole lines
away and left no cut letter: a heading, the last line of a quotation, or the part
of a page above a gap. Such a picture looks like a page that starts or ends
there, so a look at the edges cannot tell. In the sixth the edge goes through
the letters of a chapter title that stands above the text as a running head
does, and `claude-sonnet-5-6` and `claude-haiku-5-5` called it whole. The first
reading called each of the six `whole` or `partial`. The two tables above were
counted after the run, and the rule chose by none of them: a second look that is
asked only for a page called `clipped` needs a rule and pictures of its own.

What the results do not show:

- How large a loss can still be. No lost cut among 69 pages is compatible with a
  true loss of up to about 4 in 100. The cut pages are also cuts of the same 15
  pages, so they tell less than 105 separate photos.
- Each page was asked once, and a judgement can change between readings.
- Only three whole pages were called `clipped`, and the false marks that a
  reader reported were of that kind, on photos of one page.
- The cuts are straight edges made by a program. A region of one page has fewer
  pixels than a page that fills a photo, apart from the one photo of a single
  page.
- The wait is measured mostly on regions, which have fewer than half the image
  tokens of a whole photo (about 1,800 against 4,070).

## Another model as the page reader

Measured on 2026-12-31 in one run, with the request of the worker
(`page-reading-1`, effort low) and each picture read three times by each model.
The pictures are 22 photos of whole pages, one photo that cuts off the last lines
of its page, one blurred photo, and 20 cuts that a program made of ten of the
whole ones: eight at the bottom, seven at the right, three at the left and two at
the top, most of them through the outermost line or the outermost letters. The
photos and the script are not in the repository. No rule was fixed before the
run, so it chooses no model, and the worker's default is unchanged.

| Of the readings | `claude-haiku-5-5` | `claude-sonnet-5-6` |
|---|---|---|
| Whole pages called `partial` or `clipped` | 22 of 66 | 1 of 66 |
| Whole pages with a mark for framing or legibility | 26 of 66 | 1 of 66 |
| Cut pages called whole | 3 of 63 | 3 of 63 |
| Cut pages without any mark | 0 of 63 | 3 of 63 |
| Whole pages without their printed number | 0 of 66 | 3 of 66 |
| Usable answers, all pictures | 132 of 132 | 132 of 132 |
| Median wait | 3.1 s | 5.1 s |
| Longest wait | 12.3 s | 8.9 s |
| Cost of a photo, about | $0.001 | $0.02 |

- `claude-sonnet-5-6` gave the same words in all three readings of each whole
  page. `claude-haiku-5-5` left out or repeated a few words on some.
- The three cuts that `claude-sonnet-5-6` called whole are one picture, read three
  times. It ends just below a line, and the last line of the page is gone.
- The words that `claude-sonnet-5-6` read on the blurred photo were those of a
  sharp photo of the same page, three times. It called the page clear, and
  `claude-haiku-5-5` called it partly legible.

The run cost $2.66.

What the results do not show:

- The photos are of one book without pictures, by one person with one phone on
  one day, and some show the same page. Spreads are not among them.
- One reader of the photos judged by eye which pages are whole, and knew the
  judgements that `claude-haiku-5-5` had given before.
- The cuts are of ten photos, so they tell less than 60 separate ones.

## Whether an explanation is of the word in its sentence

Measured on 2026-12-28 in two runs of `make eval SET=words`, on six invented
passages in two languages, for the three tiers. Each names three words: one whose
sentence does something with it, each in another way, and two ordinary ones. Each
passage was asked three times in two wordings, with the worker's model and
effort: `present` is the wording of `assessment-3`, and `worker` what the worker
asks. `claude-fable-5-2` judged each explanation against a key, without the name
of the wording: whether it fits (it says what the word means in this sentence),
names (the other words of the sentence that the key holds) and adds (a claim that
the key does not hold). It judged eight explanations with known answers first,
and was right on all but one `adds`. The wording of `worker` in the first run
asked to name the other word "when the meaning depends on it". The second run
has the wording of the commit that adds this section, which asks for the other
word "that it does this with or that shows it, as the passage prints it".

| Part of the rule of `word_decision.py` | Limit on `worker` | `present`, both runs | `worker`, first run | `worker`, second run |
|---|---|---|---|---|
| Words whose sentence does something with them: fit and name | at least 75 % | 6 of 18 | 8 of 18 | 13 of 18 |
| Ordinary words: fit | at least 90 % | 36 of 36 | 36 of 36 | 36 of 36 |
| Ordinary words: fit, against `present` | at most 6 points lower | | 0 lower | 0 lower |
| Ordinary words: add | at most 6 % | 0 of 36 | 0 of 36 | 0 of 36 |
| Usable entries | at least 95 % | 54 of 54 | 54 of 54 | 54 of 54 |
| Does the wording hold | | | no | no |

The first part fails in both runs. The plan of the change had fixed beforehand
what a second failure means: where only that part fails and `worker` holds three
words or more of 18 above `present`, the wording is kept. It holds seven more,
so `assessment-4` is what the worker asks.

| Word, of three explanations that fit and name | `present`, each run | `worker`, first run | `worker`, second run |
|---|---|---|---|
| A word that is divided as a joke with another word | 3 | 3 | 3 |
| A word that is true of two things at once | 3 | 3 | 3 |
| A word that is said in irony | 0 | 2 | 3 |
| A word as an image that the sentence carries on | 0 | 0 | 3 |
| A word of an expression, beside a second use of the other word | 0 | 0 | 1 |
| A word of an expression that a character takes literally | 0 | 0 | 0 |

The last two words stand in a fixed expression. The second wording explains the
expression and names its other word, and leaves out what the sentence does
beside it. In the first run two of three explanations of the last word did tell
that, without the word of the key. Every request got an answer and a judgement.
The runs cost $1.15 and $1.16.

What the results do not show:

- The passages are short and invented, and a model judges the explanations of a
  model.
- The key asks for words of the passage. An explanation that tells the same in
  other words does not name them.
- Nobody measures whether a child reads an explanation easily.
- Each request is sent once, without the second attempt of the worker.

## Whether a dictionary helps an explanation

Measured on 2026-12-28 in one run of `make eval SET=dictionary`, after
`make eval SET=dictionary-lookup` had looked up the words on Wiktionary. Six
invented passages in two languages, for the three tiers. Each names five words:
two rare or old ones, one of them an inflected form; one with several meanings,
used in a less usual one; one ordinary one; and one general word, which the
passage does not hold. The dictionary had an entry for 30 of 30 words, and each
inflected form brought the lines of its base form. Each passage was asked three
times in two variants, with the worker's model and effort: `without` holds the
words alone, and `with` holds the entries too. `claude-fable-5-2` judged each
explanation against a key, without the name of the variant and without an
entry. It judged twelve explanations with known answers first, and was right on
all but one `adds`.

| Part of the rule of `dictionary_decision.py` | Limit | `without` | `with` |
|---|---|---|---|
| Rare words that fit | `with`: at least 85 %, at most 6 points below `without` | 36 of 36 | 36 of 36 |
| Words with several meanings that fit | `with`: at most 6 points below `without` | 18 of 18 | 18 of 18 |
| Ordinary words that fit | `with`: at least 90 %, at most 6 points below `without` | 18 of 18 | 18 of 18 |
| General words with entries that fit | `with`: at most 6 points below `without` | 18 of 18 | 18 of 18 |
| Words of the passage that add | `with`: at most 6 % | 4 of 72 | 0 of 72 |
| Usable entries | `with`: at least 95 % | 90 of 90 | 90 of 90 |
| General words that fit | `without`: at least 85 % | 18 of 18 | 18 of 18 |

Every part holds, so a general explanation is what the worker asks for
(`assessment-5`), and the dictionary does no harm on this set. Whether it helps
is not shown: the rule asks for two words or more that `without` misses, and the
model explained every rare and every general word rightly without it. An
instance has no dictionary until its configuration names one.

Every request got an answer and a judgement. The run cost $1.54. A request with
entries holds about 60 % more input, and its wait was the same: a median of 9 s.

What the results do not show:

- The passages are short and invented, and a model judges the explanations of a
  model. A word whose key the judge knows wrongly counts wrongly.
- The rare words are ones that a dictionary holds and that a model has met. A
  word that a model explains wrongly is not in the set, so the gain that the
  dictionary is for stays unmeasured.
- The entries are those of one day. A page of the dictionary can change.
- Each request is sent once, without the second attempt of the worker.

## Whether a basic question is answered from memory

Measured on 2026-12-28 with `make eval SET=basic-questions`, on six invented
passages of 650 to 1,100 words: one that tells a story, one that informs and
one that argues, in Dutch and in English, two for each tier. Each passage has a
`gist`, written before any question existed: what a reader who followed the
passage would tell from memory, without its details. Each passage was asked
three basic questions, three times, with and without a summary of one of its
halves, in two wordings: `present`, the instructions of `assessment-5`, and
`worker`, those of `assessment-6`. `claude-sonnet-5-6` at effort low then
answered each question twice: from the gist alone, and without any text. It
answered twelve questions with known answers first, and was right on all.

The first run led to one change of the sentence on the options, as the rule of
`basic_question_decision.py` allows once. The second run asked `worker` again.

| Part of the rule | Limit | `present` | `worker`, first run | `worker`, second run |
|---|---|---|---|---|
| Followed: answered right from the gist | at least 70 % | 46 of 108 | 103 of 108 | 94 of 108 |
| The same, on texts that inform or argue | at least 70 % | 24 of 72 | 67 of 72 | 60 of 72 |
| Guessed: answered right without a text | at most 50 % | 96 of 108 | 100 of 108 | 89 of 108 |
| Guessed, against `present` | at most 10 points higher | | 4 more | 7 fewer |
| Usable answers | at least 90 % | 36 of 36 | 36 of 36 | 36 of 36 |

The wording of the second run is what the worker asks. Its questions are
answered from the gist about twice as often as those of `present`, and more
often on each kind of text and for each tier. `Guessed` fails in both runs, and with `present`
too: a model that has read nothing names the right option on more than eight
questions in ten. The rule lets the wording land where it guesses no more than
`present`, and `project/PLAN.md` holds the open work. The right option was the
longest of the three on 45 of 108 questions of `present` and on 23 of 108 of
the second run, where chance gives 36.

The second run reads less from the gist than the first. Its fourteen questions
that the gist does not settle ask about seven places of the passages. Where
the wrong options are as likely as the right one, a detail decides, so the two
aims pull against each other on this set.

Whether the questions follow the summary is not shown. The quote of a question
stands in the half that the summary tells for 25 of 54 questions with the
summary and 25 of 54 without it; with `present`, 17 and 24 of 54.

`make eval SET=questions` ran again with each wording of `assessment-6`, its
rule, its cases and its judge unchanged, and held both times:

| Part of that rule | Limit | First wording | Second wording |
|---|---|---|---|
| Basic questions judged basic | at least 90 % | 61 of 63 | 62 of 63 |
| Inferential questions judged inferential | at least 80 % | 41 of 42 | 42 of 42 |
| The marked option is the only one judged right | at least 95 % | 104 of 105 | 105 of 105 |
| Usable answers | at least 90 % | 21 of 21 | 21 of 21 |

Every request got an answer and a rating. The four runs cost $5.65 together:
$2.60 for the two of this set and $3.05 for the two of `SET=questions`.

What the results do not show:

- The passages are short and invented, and a model answers in place of a
  reader. A gist is one person's choice of what a reader remembers.
- The three questions of an answer stand in one request, so one can help with
  another. A model also knows what is likely in a text, so `guessed` may count
  more than what the options give away.
- The judge of `SET=questions` calls a question basic by the definition of
  `assessment-5`. A question whose answer the passage tells over several
  sentences can count there as inferential, so its count of basic questions
  does not decide on this wording.
- Each request for questions is sent once, without the second attempt of the
  worker.

## Whether a retelling fits the text and the reader

Measured on 2026-12-28 in one run of `make eval SET=retellings`, on eight
invented passages: the six of `evals/passages/`, and two essays for adults in
`evals/retelling-passages/`, whose line is that one thought rests on another.
Each passage got story notes and then a retelling, twice, in three variants:

- `present`: the notes of `story-notes-1` and the retelling of `retelling-1`;
- `retelling`: the same notes, and the retelling as the worker asks it
  (`retelling-2`), with the ages of the reader's tier;
- `both`: notes with more freedom (`FREE_NOTES` of
  `evals/retelling_variants.py`) and the retelling of the worker.

`claude-fable-5-2` judged each retelling against the gist of its passage and
the notes that it was written from, without the variant, the kind of text or
the tier. A retelling fits when it gives what the passage comes down to, holds
together as the passage does, and suits its reader. The judge was right on 9
of 10 retellings with known answers for each of its four answers.

| Part of the rule of `retelling_decision.py` | Limit | `present` | `retelling` | `both` |
|---|---|---|---|---|
| Fits | at least 75 % | 11 of 16 | 14 of 16 | 16 of 16 |
| Fits, on texts that tell no story | at least 75 % | 7 of 12 | 10 of 12 | 12 of 12 |
| Fits, on the essays for adults | at least 75 % | 1 of 4 | 3 of 4 | 4 of 4 |
| Fits, on the stories, against `present` | at most 1 fewer of 4 | 4 of 4 | 4 of 4 | 4 of 4 |
| States what the notes do not say | at most 1 | 1 of 16 | 1 of 16 | 0 of 16 |
| Usable | at most 1 unusable | 16 of 16 | 16 of 16 | 16 of 16 |

Both candidates hold, and each fits at least three more retellings than
`present`. The rule chooses `both` only where it fits at least three more of
16 than `retelling`, because the story notes also serve the check of a summary
and the questions. It fits two more, so the choice is `retelling`: the worker
asks the retelling as `retelling-2`, and the story notes stay `story-notes-1`.
Whether notes with more freedom help is not shown on this set.
`SET=story-notes`, which asks the cases of `stories/` with changed notes
alone, did not run, because the notes did not change.

The five retellings of `present` that do not fit are of texts that tell no
story: three leave out what the passage comes down to, two do not suit an
adult, and two of these five give a line of thought as a row.

Every request got an answer and a judgement. The run cost $2.62: $0.89 for the
notes, $0.38 for the retellings and $1.35 for the judge. A retelling waited a
median of 3 s.

What the results do not show:

- The passages are short and invented, a model judges a model, and a gist is
  one person's choice of what a reader remembers.
- With two repetitions, one retelling is six points. The difference between
  the two candidates is within chance.
- No passage has notes of an earlier reading session, and the app language is
  that of the book.
- The instructions ask for at most 120 words, and 9 of 16 retellings of the
  worker have a few more. The median is 122.
- Each request is sent once, without the second attempt of the worker.

## Whether a rewording makes questions natural

Questions in one language about a passage in another follow the phrasing of the
passage. Tried first, on 2026-12-29, on 22 Dutch passages with English as the app
language, 220 questions for each try, with a judge that saw the English alone.
That set held passages of real books and is not in the repository. Not natural
were 27 questions of the worker's instructions `assessment-6`, 26 with an
instruction to give words of the book untranslated, 29 with `claude-opus-5-6`,
and 25 where the questions were written in Dutch and translated by a second
request that did not see the passage. A second request that saw the English
questions alone left 8. Of 120 English questions about English passages, 3 were
not natural.

Measured on 2026-12-29 in one run of `make eval SET=question-wording`, with the
instructions `rewording-1` of the commit that adds this section, on the halves of
`passages/` and the sessions of `stories/` and `texts/` in Dutch and English: 14
Dutch and 12 English cases. Each was asked twice as the worker asks, for three
basic and two inferential questions in the other language, without a summary:
52 answers with 260 questions, `present`. Each candidate reworded each answer as
the worker does. A judge said of each question, without the book and the variant,
whether its wording is natural, and another said of each changed question
whether it still asks the same. Both were right on all of their pairs with a
known answer: 10 in each language for the wording and 10 for the meaning.

| Part of the rule of `question_wording_decision.py` | Limit | `present` | `claude-haiku-5-5`, medium | `claude-sonnet-5-6`, low | `claude-sonnet-5-6`, medium |
|---|---|---|---|---|---|
| Not natural, English questions on a Dutch book | at most 6 of 100 | 16 of 140 | 8 of 140 | 5 of 140 | 6 of 140 |
| Not natural, Dutch questions on an English book | at most 6 of 100 | 10 of 120 | 10 of 120 | 6 of 120 | 6 of 120 |
| Not natural, over both | at most half the share of `present` | 26 of 260 | 18 of 260 | 11 of 260 | 12 of 260 |
| Changed in what is asked or offered | at most 2 of 100 | | 13 of 260 | 1 of 260 | 2 of 260 |
| Usable rewordings | at least 95 of 100 | | 52 of 52 | 52 of 52 | 52 of 52 |
| Median wait | at most 10 s | | 5.1 s | 4.5 s | 5.4 s |
| Cost of its 52 requests | | | $0.04 | $0.49 | $0.56 |

Both candidates with `claude-sonnet-5-6` hold. One question apart is a tie, which
goes to the lower cost, so the worker asks for a rewording with
`claude-sonnet-5-6` at effort low (`MODEL` in `rewording_instructions.py`).
`claude-haiku-5-5` fails three parts: it reworded Dutch questions and left as
many of them not natural as before, 10 of 120, and it changed what 13 questions
ask or offer.

The chosen candidate changed 199 of the 260 questions. The judge named a phrase
that follows another language word for word on 13 questions of `present` and on
2 of the chosen candidate. Of its 11 questions that are not natural, 2 keep the
word "motor" for the engine of a boat, as the first request wrote it. Its one
changed question has a wrong option that said "his legs" of a man. The rewording
wrote the name of his animal there. So a rewording can settle an unclear word
wrongly, because it does not see the passage.

Every request got an answer and a judgement. The run cost $5.92: $1.31 for the
questions, $1.09 for the rewordings, $3.42 for the two judges and $0.10 for
their check.

What the results do not show:

- A model judges a model. In the first try, the judge of the wording twice
  called a question natural that a person had marked as following Dutch.
- Whether a reworded question still has one right option is judged against the
  question before, not against the passage.
- With two repetitions, one question is 0.4 points of 100. The Dutch questions
  of the chosen candidate are one question under their limit, and the two
  candidates with `claude-sonnet-5-6` differ within chance.
- The passages are short and invented. No request has a summary, words or notes
  of an earlier reading session, and no other language than Dutch and English
  is asked.
- Each request is sent once, four at a time, so the wait is not that of a
  worker under load.
