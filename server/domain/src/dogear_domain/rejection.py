"""The answer of the domain to an input or a transition that it refuses.

A function returns ``Rejected`` for what a person can cause, such as a blank
title. It raises for a fault, such as a clock that runs backwards.
"""

from typing import final, override


@final
class Rejected[Code: str]:
    """The reason as a code. The browser app turns the code into text.

    The code is read-only, which makes ``Rejected`` covariant: a
    ``Rejected["summary_blank"]`` is accepted wherever a wider set of codes
    is. A dataclass is invariant, hence the class is written out.
    """

    __slots__ = ("_code",)
    __match_args__ = ("code",)

    def __init__(self, code: Code) -> None:
        self._code = code

    @property
    def code(self) -> Code:
        return self._code

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, Rejected) and other.code == self._code

    @override
    def __hash__(self) -> int:
        return hash((Rejected, self._code))

    @override
    def __repr__(self) -> str:
        return f"Rejected({self._code!r})"
