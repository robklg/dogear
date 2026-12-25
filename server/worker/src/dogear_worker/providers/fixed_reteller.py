"""A reteller that calls no model. It serves local runs and tests of the whole app."""

from typing import override

from dogear_worker.ports import BrokenOutput, ProviderUnavailable, Reteller, Told

FIXED_RETELLING = Told(text="An owl woke first.", model_id="fixed")


class FixedReteller(Reteller):
    @override
    async def retell(
        self, instructions: str, material: str
    ) -> Told | BrokenOutput | ProviderUnavailable:
        return FIXED_RETELLING
