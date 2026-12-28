"""The wording of `assessment-5` on basic questions, which the set `basic-questions` compares with.

The wording `present` asks as the worker does, with these texts in place of its
`BASIC` and its `QUESTIONS`.
"""

PRESENT_BASIC = (
    "In basic_questions, write exactly {basic} questions whose answer the passage states: what "
    "happened, to whom, where, or a reason that the passage gives. Spread them over the passage, "
    "and choose them as if there were no summary.\n"
)
PRESENT_QUESTIONS = (
    "Each question has three options, answer, which is the number of the right one counted "
    "from 0, and passage_quote, the sentence of the passage that answers it or shows the answer "
    "best, copied literally and never translated. Write each question and its options in {own}, "
    "in words that a child {ages} reads easily. "
)
