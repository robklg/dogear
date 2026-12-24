"""A page break checker for an instance that does not read pages."""

from typing import override

from dogear_worker.ports import BreakChecked, BrokenOutput, PageBreakChecker, ProviderUnavailable


class NoPageBreakChecker(PageBreakChecker):
    @override
    async def check_break(
        self, instructions: str, material: str
    ) -> BreakChecked | BrokenOutput | ProviderUnavailable:
        return ProviderUnavailable()
