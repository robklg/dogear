"""A page break checker that calls no model.

It serves local runs and tests of the whole app. It finds every page break
unclear, so the page numbers alone tell which pages are missing.
"""

from typing import override

from dogear_worker.ports import BreakChecked, BrokenOutput, PageBreakChecker, ProviderUnavailable


class FixedPageBreakChecker(PageBreakChecker):
    @override
    async def check_break(
        self, instructions: str, material: str
    ) -> BreakChecked | BrokenOutput | ProviderUnavailable:
        return BreakChecked(answer="unclear", model_id="fixed")
