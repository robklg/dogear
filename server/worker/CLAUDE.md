# Worker

The LLM worker: assessments and recognitions. It answers a request of the
worker contract with the help of an LLM provider or a recogniser, and stores
nothing.

## Requirements

### ASM-005 An assessment names its origin
When the assessment worker assesses a reading session, the assessment worker
shall answer with the ID of the model and the version of the rubric that it
used, followed by the version of the rewording where a question was reworded.
Rationale: the core server stores the origin with the assessment, so assessments
stay comparable when a model, a rubric or a rewording changes.

### ASM-006 No assessment without a judgement
If the LLM provider gives no usable answer, then the assessment worker shall
answer that it is unavailable.
Rationale: the core server stores an assessment as a fact, and tries one that
failed again.

### QUIZ-003 Questions as asked for
The assessment worker shall answer with exactly the number of basic questions
and of inferential questions that the request asks.
Rationale: the core server decides what a reader is asked, and a missing basic
question would change what understanding means.

### QUIZ-004 An assessment that breaks the format
If the output of the LLM provider breaks the format, then the assessment worker
shall ask once more, naming the broken rules, within its time limit, and then
answer that it is unavailable.
Rationale: as SCAN-006, a bound keeps the wait and the cost predictable.

### QUIZ-008 A basic question is answered from memory
When an assessment request asks for basic questions, the assessment worker shall
ask the model to decide what matters in the passage, and to write questions that a
reader who followed the passage answers from memory and whose answer the passage
tells.
Rationale: a question about a detail of one sentence shows who looked it up. An
instruction that names a type of question steers to that type, and texts differ in
what matters in them.

### QUIZ-009 Options that give nothing away
When an assessment request asks for basic or inferential questions, the assessment
worker shall ask the model for options of these questions whose form does not tell
which one is right, and for wrong options that a reader who did not follow the
passage could take.
Rationale: a question that is answered by its options shows nothing about the
reading. A list of signs to avoid would never be complete.

### QUIZ-010 A rewording where the languages differ
Where the assessment worker has a model for the rewording, when an assessment
request names an app language other than the book language and asks for basic or
inferential questions, the assessment worker shall ask that model to word these
questions and their options as a native writer of the app language would, from
the questions alone.
Rationale: a model that writes in one language about a text in another follows
the phrasing of the text, and a request without the text does not.

### QUIZ-011 A rewording changes the words and nothing else
The assessment worker shall change by a rewording nothing but the text of a basic
or inferential question and of its options.
Rationale: the first request decided what is asked and what is right, with the
passage at hand.

### QUIZ-012 A rewording that fails
If a rewording gives no usable answer within its time limit, or gives a question
outside the worker contract, with a blank text or with options that are not all
different, then the assessment worker shall answer with that question as it was
written first.
Rationale: an awkward question still tests the reading, and no assessment is lost
for it.

### ASM-007 The LLM provider is chosen explicitly
If its configuration names no known LLM provider, then the assessment worker
shall refuse to start.
Rationale: the fixed provider judges nothing, and an instance reaches Anthropic
only where its configuration asks for it.

### ASM-011 A refusal is a code
If the assessment worker refuses a request, then the assessment worker shall
answer with the status of the refusal and a `Problem` of the worker contract:
one member, `code`, and no text. A refusal with raw answers holds that
`Problem` beside them (KEPT-003).
Rationale: a refusal has one form in every component, and the log line of
the core server names the code of a refused request.

### ASM-012 The recogniser is chosen explicitly
If its configuration names no known recogniser, then the assessment worker
shall refuse to start.
Rationale: an instance reaches Anthropic only where its configuration asks
for it.

### SCAN-006 Pages that break the format are asked again
If the output of the page reader breaks the format of pages, then the
assessment worker shall ask once more, naming the broken rules, within its
time limit, and then answer that it is unavailable.
Rationale: a model can break a format, and a bound keeps the wait and the
cost of one photo predictable.

### SCAN-007 The page reader is chosen explicitly
If its configuration names no known page reader, then the assessment worker
shall refuse to start.
Rationale: a photo of a page leaves the instance only where the configuration
says so.

### KEPT-003 Raw answers on request
When a photo of pages or a reading session comes in at the path that asks for
raw answers, the assessment worker shall answer, also when no answer of the
model is usable, with what the model returned to each attempt, to each second
look and to each rewording, why it stopped, the model and the version of the
instructions.
Rationale: the worker stores nothing, and an answer that breaks the format is
the one that a person looks into.

### SCAN-018 A page is judged
When the assessment worker reads a page, the assessment worker shall answer
with its framing and its legibility.
Rationale: a reader can photograph a page again only while the book is at
hand, so the first reading has to tell that a page is cut off or unreadable.

### SCAN-062 A second look before a page is called cut off
Where the assessment worker has a model for the second look, when the page reader
calls a page partial or clipped, the assessment worker shall ask that model
whether an edge of the photo cuts text of the page, and answer that the page is
whole where the second look finds each edge clear of its text.
Rationale: many whole pages are called cut off, and a reader who photographed all
of a page has nothing to repair. A real cut without a mark costs text, so doubt
keeps the mark.

### SCAN-063 A second look takes a mark away and nothing else
The assessment worker shall change by a second look nothing but a framing that
becomes whole.
Rationale: the question is about the edges of the photo. What was read of the
page is not in question.

### SCAN-064 A second look that fails
If a second look gives no usable answer within its time limit, then the
assessment worker shall answer with the framing that the page reader gave.
Rationale: a reader waits for the photo. A mark that stays costs one look at the
page, and a mark that is lost costs text.

### SCAN-040 The check of a page break
When the assessment worker checks a page break, the assessment worker shall
answer with the model and the version of the instructions. If the output of the
page break checker breaks the format, then the assessment worker shall ask once
more, naming the broken rules, within its time limit, and then answer that it is
unavailable.
Rationale: as FOLLOW-009 and SCAN-006, and a reader waits for this answer.

### FOLLOW-009 Origin of story notes
When the assessment worker writes story notes, the assessment worker shall
answer with the model and the version of the instructions.
Rationale: the core server stores both, so notes stay comparable when a model
or an instruction changes.

### FOLLOW-010 Notes that break the format
If the output of the story note writer breaks the format, then the assessment
worker shall ask once more, naming the broken rules, within its time limit,
and then answer that it is unavailable.
Rationale: as SCAN-006, a bound keeps the wait and the cost predictable.

### RETELL-003 A retelling that breaks the format
If the output of the reteller breaks the format, then the assessment worker
shall ask once more, naming the broken rules, within its time limit, and then
answer that it is unavailable.
Rationale: as SCAN-006, and a reader waits for this answer.

### RETELL-006 A retelling fits the text and the reader
When the assessment worker retells story notes, the assessment worker shall ask the
model to decide what matters in the text, to tell it as the text holds it together,
and to write for a reader of the ages that the request names.
Rationale: an instruction that names a kind of text or of reader steers to that one,
and texts and readers differ.

### WORD-009 A broken entry of one word
Where an assessment request names words, the assessment worker shall answer with
an explanation and a question for each word that the model gave in the format,
and leave out the others.
Rationale: a broken explanation of one word is no reason to pay for the whole
assessment again.

### WORD-010 Hard words and underlines
When the assessment worker suggests hard words or reads underlines, the
assessment worker shall answer with the model and the version of the
instructions. If the output breaks the format, then the assessment worker shall
answer that it is unavailable.
Rationale: a reader waits for both, and the practice works without them, so
neither is asked twice.

### WORD-014 An explanation is of the word in its sentence
Where an assessment request names words, the assessment worker shall ask for an
explanation of what the word means in the sentence that holds it, with the other
word of that sentence where the meaning depends on it.
Rationale: the usual meaning of a word leaves a sentence unclear where its author
does something with the word. The model decides whether that is so.

### WORD-015 A line that goes on is one entry
When the assessment worker reads underlines, the assessment worker shall ask for
the words under a drawn line as one entry, also where the line goes on under the
next line of print.
Rationale: a term of several words means something as a whole, wherever the print
breaks its line.

### WORD-022 The passage decides, not the dictionary
Where an assessment request holds dictionary entries, the assessment worker shall
give them to the model with the instruction to take the meaning that fits the
sentence, to go by the passage where none does, and to take the usual meaning for
a general word.
Rationale: a dictionary lists every meaning of a word and may lack the one that
the author gives it.

### WORD-023 A general explanation is of the word alone
Where an assessment request names general words, the assessment worker shall ask
for the usual meaning of each and a question about it, and answer with each entry
that the model gave in the format, and leave out the others.
Rationale: nothing tells what the word means in the book, so nothing is said about
it. As WORD-009, one broken entry costs no assessment.

## Decisions

- `DOGEAR_PAGE_READER` also chooses the `NoteWriter`, `PageBreakChecker`,
  `Reteller`, `HardWordFinder` and `UnderlineFinder`. `DOGEAR_*_MODEL` in
  `app.py` names their models.
- A page reader is a class in `providers/` that implements the `PageReader`
  port. `app.py` chooses one by the name in `DOGEAR_PAGE_READER`: `fixed`,
  `none` or `anthropic`. The `anthropic` page reader needs `ANTHROPIC_API_KEY`
  and reads with `DOGEAR_PAGE_MODEL`.
- One request holds one photo. Reason: the photos of a reading session are
  read at once, so their number adds no wait.
- The page reader asks with effort `low` and leaves `thinking` unset. Reason:
  on photos of real pages a higher effort was slower and no more accurate, and
  without thinking the model read pieces of neighbouring pages.
- An LLM provider is a class in `providers/` that implements the port in
  `ports.py`. `app.py` chooses one by the name in `DOGEAR_LLM_PROVIDER`: `fixed`
  or `anthropic`. The `anthropic` provider needs `ANTHROPIC_API_KEY` and
  assesses with `DOGEAR_ASSESSMENT_MODEL`.
- A recogniser is a class in `providers/` that implements the `Recogniser`
  port in `ports.py`. `app.py` chooses one by the name in
  `DOGEAR_RECOGNISER`: `fixed`, `none` or `anthropic`. The `anthropic` recogniser
  needs `ANTHROPIC_API_KEY`. It reads photos with `DOGEAR_PHOTO_MODEL` and
  search texts with `DOGEAR_TEXT_MODEL`.
  Reason: production can read books with a model while reading sessions get
  fixed questions.
- The fixed provider gives the same questions for the same request
  and calls no model, for local runs and whole-app tests.
- The fixed recogniser reads one invented book and calls no model. The
  `none` recogniser is always unavailable.
- A change to a rubric or to instructions comes with a new version of it.
  Reason: assessments and raw answers name it.
