from uuid import uuid4

from ...domain.environment import (
    Environment,
    EnvironmentRepository,
    EnvironmentSpec,
    RepositorySource,
)
from .. import NotFoundError, TransactionScope
from ._dto import (
    EnvironmentDTO,
    ListEnvironmentsResponse,
    SaveEnvironmentRequest,
    SaveEnvironmentResponse,
)


def _dto(environment: Environment) -> EnvironmentDTO:
    return EnvironmentDTO(
        id=environment.id,
        name=environment.spec.name,
        image=environment.spec.image,
        repositories=[repo.slug for repo in environment.spec.repositories],
    )


class SaveEnvironment:
    def __init__(
        self, environments: EnvironmentRepository, transaction_scope: TransactionScope
    ) -> None:
        self._environments = environments
        self._transaction_scope = transaction_scope

    async def execute(
        self, request: SaveEnvironmentRequest, *, environment_id: str | None = None
    ) -> SaveEnvironmentResponse:
        spec = EnvironmentSpec(
            request.name.strip(),
            request.image.strip(),
            tuple(RepositorySource.parse(value) for value in request.repositories),
        )
        async with self._transaction_scope():
            if environment_id is not None:
                if await self._environments.get(environment_id) is None:
                    raise NotFoundError("Environment not found.")
            environment = Environment(environment_id or uuid4().hex, spec)
            await self._environments.save(environment)
        return SaveEnvironmentResponse(environment=_dto(environment))


class ListEnvironments:
    def __init__(self, environments: EnvironmentRepository) -> None:
        self._environments = environments

    async def execute(self) -> ListEnvironmentsResponse:
        return ListEnvironmentsResponse(
            environments=[
                _dto(environment) for environment in await self._environments.list()
            ]
        )
