from uuid import uuid4

from ....domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentRepository,
    EnvironmentSpec,
    RepositorySource,
)
from ... import TransactionScope
from ...exceptions import NotFoundError
from .._dto import SaveEnvironmentRequest, SaveEnvironmentResponse
from .._mapping import environment_dto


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
            tuple(dict.fromkeys(host.strip().lower() for host in request.https_hosts)),
        )
        async with self._transaction_scope():
            if environment_id is not None:
                current = await self._environments.get(EnvironmentId(environment_id))
                if current is None:
                    raise NotFoundError("Environment not found.")
                environment = current.reconfigure(spec)
            else:
                environment = Environment(EnvironmentId(uuid4().hex), spec)
            await self._environments.save(environment)
        return SaveEnvironmentResponse(environment=environment_dto(environment))
