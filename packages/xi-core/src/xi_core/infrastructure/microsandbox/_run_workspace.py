from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from microsandbox import MicrosandboxError

from ...application.run import (
    DiffUnavailable,
    RecordRunObservation,
    RunDiff,
    WorkspaceDiff,
    WorkspacePreparation,
)
from ...domain.run import RunId
from ...domain.session import Session
from ..github import PreparedRepository
from ._workspaces import ActiveWorkspace, MicrosandboxWorkspaces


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
            starts: dict[str, str] = {}
            for repo in workspace.repositories.values():
                slug = repo.source.slug
                try:
                    starts[slug] = await workspace.snapshot(repo, run_start=True)
                except (RuntimeError, ValueError, MicrosandboxError, OSError) as error:
                    await self._observations.execute(
                        run_id, DiffUnavailable(slug, str(error), run_only=True)
                    )
            await self._observations.execute(run_id, WorkspacePreparation(ready=True))
            try:
                yield
            finally:
                for repo in workspace.repositories.values():
                    await self._record_changes(
                        run_id, workspace, repo, starts.get(repo.source.slug)
                    )

    async def _record_changes(
        self,
        run_id: RunId,
        workspace: ActiveWorkspace,
        repo: PreparedRepository,
        start: str | None,
    ) -> None:
        slug = repo.source.slug
        try:
            end = await workspace.snapshot(repo, run_start=False)
        except (RuntimeError, ValueError, MicrosandboxError, OSError) as error:
            await self._observations.execute(run_id, DiffUnavailable(slug, str(error)))
            if start is not None:
                await self._observations.execute(
                    run_id, DiffUnavailable(slug, str(error), run_only=True)
                )
            return

        cumulative = None
        try:
            cumulative = await workspace.diff(repo, repo.base, end)
        except (RuntimeError, ValueError, MicrosandboxError, OSError) as error:
            await self._observations.execute(run_id, DiffUnavailable(slug, str(error)))
        else:
            await self._observations.execute(run_id, WorkspaceDiff(slug, cumulative))

        if start is not None:
            try:
                patch = "" if start == end else await workspace.diff(repo, start, end)
            except (RuntimeError, ValueError, MicrosandboxError, OSError) as error:
                await self._observations.execute(
                    run_id, DiffUnavailable(slug, str(error), run_only=True)
                )
            else:
                await self._observations.execute(
                    run_id, RunDiff(slug, None if patch == cumulative else patch)
                )
