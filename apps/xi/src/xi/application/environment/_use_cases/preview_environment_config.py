from collections.abc import Callable

from ....domain.environment import RepositorySource
from ....domain.environment_config import EnvironmentConfig, resolve_environment_config
from ...environment_config import (
    EnvironmentConfigPreviewResponse,
    PreviewEnvironmentConfigRequest,
    config_preview,
)


class PreviewEnvironmentConfig:
    def __init__(self, parse_repository: Callable[[str], RepositorySource]) -> None:
        self._parse_repository = parse_repository

    async def execute(
        self, request: PreviewEnvironmentConfigRequest
    ) -> EnvironmentConfigPreviewResponse:
        repositories = tuple(
            self._parse_repository(value).slug for value in request.repositories
        )
        if len(set(repositories)) != len(repositories):
            raise ValueError("A repository may only appear once.")
        config = EnvironmentConfig.parse(request.text, repositories)
        return config_preview(
            request.text, resolve_environment_config(repositories, config)
        )
