"""A reteller for an instance that does not read pages."""

from typing import override

from dogear_worker.ports import BrokenOutput, ProviderUnavailable, Reteller, Told


class NoReteller(Reteller):
    @override
    async def retell(
        self, instructions: str, material: str
    ) -> Told | BrokenOutput | ProviderUnavailable:
        return ProviderUnavailable()
