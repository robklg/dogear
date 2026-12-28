"""Which word of a passage a typed word with a typing mistake is taken as.

A mistake is a letter more, a letter less, another letter, or two neighbours that are
swapped. A space or a hyphen is no mistake: the letters are compared without them.
"""

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from functools import cache, partial
from itertools import takewhile
from unicodedata import category

from dogear_domain.reading import CLAUSE_ENDS, Words, folded, holds, quoted_words
from dogear_domain.words import usable_word

# One mistake is allowed for so many letters of the shorter of two texts.
LETTERS_A_MISTAKE = 5
# No text allows more mistakes than this.
MOST_MISTAKES = 2
# A word typed without a space or a hyphen is taken as several printed words only where the
# first and the last have so many letters. An article and the word after it often spell
# another word: "a long" and "along".
LETTERS_OF_A_PART = 3
# An ellipsis, or a dash set as hyphens. Print can set it without a space on either side, and
# the passage then holds the words around it as one.
BREAK_IN_A_WORD = re.compile(r"\u2026|\.{2,}|-{2,}")

HYPHEN = re.compile("[-\u2010\u2011]")

# The mistakes of a run of words, and by how many words it differs from what was typed.
type Rank = tuple[int, int]
# The fewest and the most words of a text: a term with hyphens is one word, or each of its
# parts is one.
type Count = tuple[int, int]


def near_match(parts: Sequence[Words], text: str) -> str | None:
    """The nearest word, or few words together, of the passage, as printed, or none.

    `parts` are the printed words of the passage, divided where pages are missing. None
    where two different words are as near, and where the nearest is too long for a word.
    """
    typed = quoted_words(text)
    letters = "".join(typed)
    if not letters:
        return None
    count = (len(typed), len(quoted_words(HYPHEN.sub(" ", text))))
    # For the letters of each near term: its best rank, and the first term with it, as printed.
    found: dict[str, tuple[Rank, str]] = {}
    longest = len(letters) + MOST_MISTAKES
    # A passage repeats its words, and equal letters are compared once.
    mistakes_of = cache(partial(_mistakes, letters))
    for part in parts:
        for clause in _clauses(part):
            for term, rank, words in _near_terms(clause, count, longest, mistakes_of):
                if term not in found or rank < found[term][0]:
                    found[term] = (rank, " ".join(words))
    if not found:
        return None
    best = min(rank for rank, _ in found.values())
    nearest = [printed for rank, printed in found.values() if rank == best]
    return usable_word(_without_punctuation(nearest[0])) if len(nearest) == 1 else None


def _near_terms(
    clause: Sequence[str], typed: Count, longest: int, mistakes_of: Callable[[str], int | None]
) -> Iterator[tuple[str, Rank, Sequence[str]]]:
    """The terms of a clause that are near what was typed: letters, rank and words.

    However many words follow each other, their letters together tell whether they are near.
    """
    fewest, most = typed
    texts = [folded(word) for word in clause]
    for start in range(len(texts)):
        for end in range(start + 1, len(texts) + 1):
            term = "".join(texts[start:end])
            if len(term) > longest:
                break
            mistakes = mistakes_of(term)
            if mistakes is None:
                continue
            ends = (texts[start], texts[end - 1])
            if most == 1 and end - start > 1 and min(map(len, ends)) < LETTERS_OF_A_PART:
                continue
            # A word at an end that takes no mistake away is a neighbour, and no part of the term.
            fewer = (
                mistakes_of("".join(texts[start + 1 : end])),
                mistakes_of("".join(texts[start : end - 1])),
            )
            if any(other is not None and other <= mistakes for other in fewer):
                continue
            words = clause[start:end]
            printed = sum(_parts_of(word) for word in words)
            yield term, (mistakes, max(fewest - printed, len(words) - most, 0)), words


def _parts_of(word: str) -> int:
    """How many words a printed word is where each part between hyphens is one."""
    return sum(1 for piece in HYPHEN.split(word) if folded(piece))


def quote_holds(quote: str, text: str) -> bool:
    """Whether a quote holds a word or term, also beside a mark that is set without a space."""
    return holds(quote, text) or holds(BREAK_IN_A_WORD.sub(" ", quote), text)


def _clauses(part: Words) -> Iterator[Sequence[str]]:
    """The printed words of a part, divided where a clause ends."""
    clause: list[str] = []
    for printed, _ in part:
        for place, word in enumerate(BREAK_IN_A_WORD.split(printed)):
            # A mark can stand before the word that follows it.
            if clause and (place or _marked(word)):
                yield clause
                clause = []
            # A piece without a letter is what stood beside the mark, such as a quotation mark.
            if folded(word):
                clause.append(word)
            if clause and _marked(reversed(word)):
                yield clause
                clause = []
    if clause:
        yield clause


def _marked(letters: Iterable[str]) -> bool:
    """Whether a mark that ends a clause comes before the first letter or digit."""
    # A quotation mark or a bracket can stand between.
    marks = takewhile(lambda letter: not letter.isalnum(), letters)
    return not CLAUSE_ENDS.isdisjoint(marks)


def _mistakes(typed: str, printed: str) -> int | None:
    """The mistakes between two texts, or None where there are more than they allow."""
    most = min(min(len(typed), len(printed)) // LETTERS_A_MISTAKE, MOST_MISTAKES)
    if typed == printed:
        return 0
    if abs(len(typed) - len(printed)) > most or not most:
        return None
    # The edit distance with transposition, one row for each letter that was typed.
    before: list[int] = []
    previous = list(range(len(printed) + 1))
    for row, letter in enumerate(typed, 1):
        current = [row]
        for column, other in enumerate(printed, 1):
            cost = min(
                previous[column] + 1,
                current[column - 1] + 1,
                previous[column - 1] + (letter != other),
            )
            swapped = row > 1 and column > 1 and letter == printed[column - 2]
            if swapped and typed[row - 2] == other:
                cost = min(cost, before[column - 2] + 1)
            current.append(cost)
        # No later row can be below the smallest of this one.
        if min(current) > most:
            return None
        before, previous = previous, current
    return previous[-1] if previous[-1] <= most else None


def _without_punctuation(text: str) -> str:
    """The text without the punctuation and the symbols at its two ends."""
    kept = [place for place, letter in enumerate(text) if category(letter)[0] not in "PS"]
    return text[kept[0] : kept[-1] + 1] if kept else ""
