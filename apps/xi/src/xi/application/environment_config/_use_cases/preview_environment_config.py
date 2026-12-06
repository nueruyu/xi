from collections.abc import Callable

from ....domain.environment import RepositorySource
from ....domain.environment_config import EnvironmentConfig, resolve_environment_config
from .._document_editor import ConfigDocumentEditor
from .._dto import EnvironmentConfigPreviewResponse, PreviewEnvironmentConfigRequest
from .._mapping import config_preview


class PreviewEnvironmentConfig:
    def __init__(
        self,
        parse_repository: Callable[[str], RepositorySource],
        editor: ConfigDocumentEditor,
    ) -> None:
        self._parse_repository = parse_repository
        self._editor = editor

    async def execute(
        self, request: PreviewEnvironmentConfigRequest
    ) -> EnvironmentConfigPreviewResponse:
        repositories = tuple(
            self._parse_repository(value).slug for value in request.repositories
        )
        if len(set(repositories)) != len(repositories):
            raise ValueError("A repository may only appear once.")
        text = self._editor.edit(request.text, request.edits)
        config = EnvironmentConfig.parse(text, repositories)
        return config_preview(text, resolve_environment_config(repositories, config))
