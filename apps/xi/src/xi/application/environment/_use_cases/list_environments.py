from ....domain.environment import EnvironmentRepository
from .._dto import ListEnvironmentsResponse
from .._mapping import environment_dto


class ListEnvironments:
    def __init__(self, environments: EnvironmentRepository) -> None:
        self._environments = environments

    async def execute(self) -> ListEnvironmentsResponse:
        return ListEnvironmentsResponse(
            environments=[
                environment_dto(environment)
                for environment in await self._environments.list()
            ]
        )
