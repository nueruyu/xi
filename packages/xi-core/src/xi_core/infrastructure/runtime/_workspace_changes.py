from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from ...application.run import (
    DiffSummary,
    DiffUnavailable,
    RecordRunObservation,
    RunDiff,
    WorkspaceDiff,
    WorkspacePreparation,
)
from ...application.workspace import WorkspaceChanges
from ...domain.run import RunId
from ...domain.session import Session
from ...workspace import DiffStat


class ObserveWorkspaceChanges:
    def __init__(
        self,
        attach: Callable[
            [RunId, Session], AbstractAsyncContextManager[WorkspaceChanges]
        ],
        observations: RecordRunObservation,
    ) -> None:
        self._attach = attach
        self._observations = observations

    @asynccontextmanager
    async def open(self, run_id: RunId, session: Session) -> AsyncGenerator[None]:
        await self._observations.execute(run_id, WorkspacePreparation(ready=False))
        async with self._attach(run_id, session) as workspace:
            starts: dict[str, str] = {}
            baselines = workspace.baselines
            for slug in baselines:
                try:
                    starts[slug] = await workspace.snapshot(slug, run_start=True)
                except Exception as error:
                    await self._observations.execute(
                        run_id, DiffUnavailable(slug, str(error), run_only=True)
                    )
            await self._observations.execute(run_id, WorkspacePreparation(ready=True))
            try:
                yield
            finally:
                for slug, base in workspace.baselines.items():
                    # A checkout created during this run started at its seed commit.
                    start = starts.get(slug) if slug in baselines else base
                    await self._record_changes(run_id, workspace, slug, base, start)

    async def _record_changes(
        self,
        run_id: RunId,
        workspace: WorkspaceChanges,
        slug: str,
        base: str,
        start: str | None,
    ) -> None:
        try:
            end = await workspace.snapshot(slug, run_start=False)
        except Exception as error:
            await self._observations.execute(run_id, DiffUnavailable(slug, str(error)))
            if start is not None:
                await self._observations.execute(
                    run_id, DiffUnavailable(slug, str(error), run_only=True)
                )
            return

        cumulative = None
        try:
            cumulative = await workspace.diff(slug, base, end)
        except Exception as error:
            await self._observations.execute(run_id, DiffUnavailable(slug, str(error)))
        else:
            observation = (
                DiffSummary(slug, cumulative.text)
                if isinstance(cumulative, DiffStat)
                else WorkspaceDiff(slug, cumulative)
            )
            await self._observations.execute(run_id, observation)

        if start is not None:
            try:
                if start == end:
                    patch = ""
                elif start == base and cumulative is not None:
                    patch = cumulative
                else:
                    patch = await workspace.diff(slug, start, end)
            except Exception as error:
                await self._observations.execute(
                    run_id, DiffUnavailable(slug, str(error), run_only=True)
                )
            else:
                await self._observations.execute(
                    run_id,
                    DiffSummary(slug, patch.text, run_only=True)
                    if isinstance(patch, DiffStat)
                    else RunDiff(slug, None if patch == cumulative else patch),
                )
