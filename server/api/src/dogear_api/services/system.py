"""Operations about the running instance."""

from dataclasses import dataclass
from typing import override

from dogear_api import models
from dogear_api.background import BackgroundWork
from dogear_api.server import HTTPResult
from dogear_api.server.services import SystemService
from dogear_application.system import SystemUseCases
from dogear_domain.rejection import Rejected

SERVICE_UNAVAILABLE = 503
OK = models.Health(status="ok")


@dataclass(frozen=True, slots=True)
class System(SystemService):
    use_cases: SystemUseCases
    background: BackgroundWork

    @override
    async def get_health(self) -> models.Health | HTTPResult[models.Unavailable]:
        """Whether a restart is needed. The database is not asked: a restart repairs no outage."""
        if self.background.stopped:
            return HTTPResult(
                SERVICE_UNAVAILABLE, models.Unavailable(code="background_work_stopped")
            )
        return OK

    @override
    async def get_readiness(self) -> models.Health | HTTPResult[models.Unavailable]:
        readiness = await self.use_cases.readiness()
        if isinstance(readiness, Rejected):
            return HTTPResult(SERVICE_UNAVAILABLE, models.Unavailable(code=readiness.code))
        return OK
