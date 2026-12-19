"""Operations about the running instance."""

from typing import override

from dogear_api import models
from dogear_api.server.services import SystemService


class System(SystemService):
    @override
    async def get_health(self) -> models.Health:
        return models.Health(status="ok")
