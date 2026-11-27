from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from ...application.run import (
    DiffUnavailable,
    RecordRunObservation,
    WorkspaceDiff,
    WorkspacePreparation,
)
from ...domain.run import RunId
from ...domain.session import Session
from ._workspaces import MicrosandboxWorkspaces


class MicrosandboxRunWorkspace:
    def __init__(
        self, workspaces: MicrosandboxWorkspaces, observations: RecordRunObservation
    ) -> None:
        self._workspaces = workspaces
        self._observations = observations

    @asynccontextmanager
    async def open(self, run_id: RunId, session: Session) -> AsyncGenerator[None]:
        await self._observations.execute(run_id, WorkspacePreparation(ready=False))
        async with self._workspaces.attach(run_id, session) as workspace:
            await self._observations.execute(run_id, WorkspacePreparation(ready=True))
            try:
                yield
            finally:
                for repository in workspace.repositories.values():
                    slug = repository.source.slug
                    try:
                        diff = await workspace.diff(repository)
                    except (RuntimeError, ValueError) as error:
                        await self._observations.execute(
                            run_id, DiffUnavailable(slug, str(error))
                        )
                    else:
                        await self._observations.execute(
                            run_id, WorkspaceDiff(slug, diff)
                        )
