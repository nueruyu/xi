from collections.abc import Callable
from uuid import uuid4

from ....domain.environment import (
    Environment,
    EnvironmentId,
    EnvironmentRepository,
    EnvironmentSpec,
    RepositorySource,
)
from ....domain.environment_policy import (
    legacy_environment_policy,
    repository_policy_text,
)
from ... import TransactionScope
from ...exceptions import NotFoundError
from .._dto import SaveEnvironmentRequest, SaveEnvironmentResponse
from .._mapping import environment_dto


class SaveEnvironment:
    def __init__(
        self,
        environments: EnvironmentRepository,
        transaction_scope: TransactionScope,
        parse_repository: Callable[[str], RepositorySource],
    ) -> None:
        self._parse_repository = parse_repository
        self._environments = environments
        self._transaction_scope = transaction_scope

    async def execute(
        self, request: SaveEnvironmentRequest, *, environment_id: str | None = None
    ) -> SaveEnvironmentResponse:
        async with self._transaction_scope():
            current = None
            if environment_id is not None:
                current = await self._environments.get(EnvironmentId(environment_id))
                if current is None:
                    raise NotFoundError("Environment not found.")
            text = request.environment_policy
            if text is None:
                text = current.spec.policy if current else ""
            if request.https_hosts is not None:
                if request.environment_policy is None:
                    text = repository_policy_text(text)
                text = legacy_environment_policy(text, request.https_hosts)
            spec = EnvironmentSpec(
                request.name.strip(),
                current.spec.image
                if current and "image" not in request.model_fields_set
                else request.image.strip(),
                tuple(self._parse_repository(value) for value in request.repositories),
                text,
            )
            environment = (
                current.reconfigure(spec)
                if current
                else Environment(EnvironmentId(uuid4().hex), spec)
            )
            await self._environments.save(environment)
        return SaveEnvironmentResponse(environment=environment_dto(environment))
