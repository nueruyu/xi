from ....domain.environment_config import EnvironmentConfig, resolve_environment_config
from ....domain.session import SessionId, SessionRepository
from ...environment_config import (
    EnvironmentConfigPreviewResponse,
    PreviewSessionConfigRequest,
    config_preview,
)
from ...exceptions import NotFoundError


class PreviewSessionConfig:
    def __init__(self, sessions: SessionRepository) -> None:
        self._sessions = sessions

    async def execute(
        self, session_id: str, request: PreviewSessionConfigRequest
    ) -> EnvironmentConfigPreviewResponse:
        session = await self._sessions.get(SessionId(session_id))
        if session is None:
            raise NotFoundError("Session not found.")
        environment = session.environment
        repositories = tuple(repo.slug for repo in environment.repositories)
        config = EnvironmentConfig.parse(request.text, repositories)
        return config_preview(
            request.text,
            resolve_environment_config(
                repositories,
                environment.config,
                config,
                default_https_hosts=environment.default_https_hosts,
            ),
        )
