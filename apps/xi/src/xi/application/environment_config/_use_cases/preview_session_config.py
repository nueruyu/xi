from ....domain.environment_config import EnvironmentConfig, resolve_environment_config
from ....domain.session import SessionId, SessionRepository
from ...exceptions import NotFoundError
from .._document_editor import ConfigDocumentEditor
from .._dto import EnvironmentConfigPreviewResponse, PreviewSessionConfigRequest
from .._mapping import config_preview


class PreviewSessionConfig:
    def __init__(
        self, sessions: SessionRepository, editor: ConfigDocumentEditor
    ) -> None:
        self._sessions = sessions
        self._editor = editor

    async def execute(
        self, session_id: str, request: PreviewSessionConfigRequest
    ) -> EnvironmentConfigPreviewResponse:
        session = await self._sessions.get(SessionId(session_id))
        if session is None:
            raise NotFoundError("Session not found.")
        environment = session.environment
        repositories = tuple(repo.slug for repo in environment.repositories)
        text = self._editor.edit(request.text, request.edits)
        config = EnvironmentConfig.parse(text, repositories)
        return config_preview(
            text,
            resolve_environment_config(
                repositories,
                environment.config,
                config,
                default_https_hosts=environment.default_https_hosts,
            ),
        )
