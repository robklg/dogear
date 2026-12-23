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

### SCAN-001 What a photo of pages shows is stored
When a reader sends a photo of pages of a stopped reading session, the core
server shall store the number, the text and the word count of each page that
is read on it, with the model that read it.
Rationale: statistics count the words, and the app follows the book by its
text.

### SCAN-004 A repeated photo
When a photo is repeated with the identifier of a recorded scan, the core
server shall answer with the recorded pages and read nothing.
Rationale: the answer to a photo can be lost, and a second reading costs money
and can differ.

### SCAN-005 A finished book keeps no text
When a reader finishes a book, the core server shall remove the text of every
page that the reader scanned of it, and keep the word counts.
Rationale: the text is needed to follow the book, and a finished book is not
followed. The instance collects no copies of books.

### SCAN-009 Pages keep their order
The core server shall order the pages of a reading session by the time at
which their photos were taken.
Rationale: photos are read at the same time and answered in any order, and the
app follows the story by its text.

### SCAN-010 A removed photo
When a reader removes a photo of a reading session, the core server shall
remove its pages with their text and words, store no page of it that is read
afterwards, and keep counting it among the photos of the session.
Rationale: a reader takes a wrong or blurred photo, also one whose answer was
lost, and the count keeps the bound of SCAN-003.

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

### BOOK-003 A book is found in the catalogue
When a reader or a parent searches with a title, an author, both, or an ISBN,
the core server shall answer with at most five candidates per
page, up to ten pages, each with the title and, where known, the authors, the translator, the
language, the page counts and the cover, and say whether a next page exists.
Rationale: nobody has to copy the properties of a book by hand, and a book that
is not among the first candidates can still be found.

### BOOK-008 A search in one language
Where a search names a language, the core server shall answer only with
candidates in that language.
Rationale: a reader reads a book in one language, and its title, page count and
cover differ per language.

### BOOK-009 A search for one author
Where a search names an author, the core server shall answer only with books of
that author that the catalogue finds.
Rationale: a common title gives many books, and the author tells them apart.

### BOOK-010 A book is read from a photo
When a reader or a parent sends a photo of a book, the core server shall
answer with the title, the author, the translator, the ISBN and the language
that the LLM reads in it, where it reads them.
Rationale: nobody has to type a title or an ISBN off a cover.

### BOOK-015 An edition is named
Where the catalogue names them, the core server shall give each candidate the
publisher and the year of its edition.
Rationale: editions of one work share a title, and a person tells them apart
by publisher and year.

### BOOK-011 A book is read from a search text
When a reader or a parent sends a search text, the core server shall answer
with the title and the author that the LLM reads in it.
Rationale: a text that mixes a title and an author still finds the book.

### BOOK-012 An empty recognition starts no search
If the LLM names no title and no ISBN, then the core server shall answer with
the code `book_not_recognised`.
Rationale: an empty recognition starts no search.

### BOOK-013 A search the catalogue cannot answer goes to the fallback
When the catalogue finds nothing for a page of a search, the core server shall
answer that page from the fallback catalogue, where the instance has one.
Rationale: one catalogue does not hold every book.

### BOOK-005 A book keeps the cover of its candidate
When a book is added with the cover of a candidate, the core server shall
store the cover in the same unit of work as the book. If the catalogue does
not give the cover, then the core server shall add the book without a cover.
Rationale: a stored cover does not depend on the catalogue, and a missing
picture stops nobody from adding a book.

### SYS-001 No request for a core server without its database
While the database gives no answer, the core server shall answer a request
for its readiness with status 503 and the code `database_unreachable`.
Rationale: Kubernetes sends requests only to an instance that can serve
them, and restarts none for an outage that a restart does not repair.
