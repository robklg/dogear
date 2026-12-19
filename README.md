# Dogear

A web application for kids who want to improve their reading: timed reading
sessions, a summary after each session, a short quiz, and progress over time.

## Setup

Requires git, GNU Make and Python 3.9 or later.

1. Create `~/.config/dogear/private-terms.txt`. List one term per line that
   must stay out of the repository, such as names and places. An empty file
   is valid. The git hooks read it.
2. Run `make setup`.

`make` lists all targets.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).
