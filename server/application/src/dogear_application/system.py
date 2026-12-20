"""What the running instance reports about itself."""

from dataclasses import dataclass
from typing import Literal

from dogear_application.ports import Database
from dogear_domain.rejection import Rejected

type ReadinessRejection = Literal["database_unreachable"]


@dataclass(frozen=True, slots=True)
class SystemUseCases:
    database: Database

    async def readiness(self) -> Rejected[ReadinessRejection] | None:
        """Why the core server can serve no request now. None when it can."""
        if await self.database.reachable():
            return None
        return Rejected("database_unreachable")
