from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from ....domain.run import RunId
from ....domain.session import Session
from ....workspace import DiffStat
from ... import TransactionScope
from ...run import (
    DiffSummary,
    DiffUnavailable,
    ExecutionObservation,
    RecordObservation,
    RunDiff,
    RunObservation,
    WorkspaceDiff,
    WorkspacePreparation,
)
from .._open_workspace import WorkspaceChanges


def _observed_diff(
    repository: str,
    patch: str | DiffStat,
    *,
    run_only: bool,
    cumulative: str | DiffStat | None,
) -> DiffSummary | RunDiff | WorkspaceDiff:
    if isinstance(patch, DiffStat):
        return DiffSummary(repository, patch.text, run_only=run_only)
    if run_only:
        return RunDiff(repository, None if patch == cumulative else patch)
    return WorkspaceDiff(repository, patch)


class ObserveWorkspaceChanges:
    def __init__(
        self,
        attach: Callable[
            [RunId, Session], AbstractAsyncContextManager[WorkspaceChanges]
        ],
        record: RecordObservation,
        transaction: TransactionScope,
    ) -> None:
        self._attach = attach
        self._record_observation = record
        self._transaction = transaction

    async def _record(self, run_id: RunId, observed: ExecutionObservation) -> None:
        async with self._transaction():
            await self._record_observation(RunObservation(run_id, observed))

    @asynccontextmanager
    async def open(self, run_id: RunId, session: Session) -> AsyncGenerator[None]:
        await self._record(run_id, WorkspacePreparation(ready=False))
        async with self._attach(run_id, session) as workspace:
            starts: dict[str, str | None] = {}
            for slug in tuple(workspace.baselines):
                try:
                    starts[slug] = await workspace.snapshot(slug, run_start=True)
                except Exception as error:
                    starts[slug] = None
                    await self._record(
                        run_id, DiffUnavailable(slug, str(error), run_only=True)
                    )
            await self._record(run_id, WorkspacePreparation(ready=True))
            try:
                yield
            finally:
                for slug, base in workspace.baselines.items():
                    # A repository first opened during the run started at its baseline.
                    await self._record_changes(
                        run_id, workspace, slug, base, starts.get(slug, base)
                    )

    async def _record_changes(
        self,
        run_id: RunId,
        workspace: WorkspaceChanges,
        slug: str,
        base: str,
        start: str | None,
    ) -> None:
        comparisons = [(base, False)]
        if start is not None:
            comparisons.append((start, True))
        try:
            end = await workspace.snapshot(slug, run_start=False)
        except Exception as error:
            for _, run_only in comparisons:
                await self._record(
                    run_id, DiffUnavailable(slug, str(error), run_only=run_only)
                )
            return

        cumulative: str | DiffStat | None = None
        for revision, run_only in comparisons:
            if revision == end:
                patch = ""
            elif revision == base and cumulative is not None:
                patch = cumulative
            else:
                try:
                    patch = await workspace.diff(slug, revision, end)
                except Exception as error:
                    await self._record(
                        run_id, DiffUnavailable(slug, str(error), run_only=run_only)
                    )
                    continue
            await self._record(
                run_id,
                _observed_diff(slug, patch, run_only=run_only, cumulative=cumulative),
            )
            if not run_only:
                cumulative = patch
