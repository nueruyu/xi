import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from time import monotonic

from xi_git import DiffStat

from ...application.run import (
    DiffSummary,
    DiffUnavailable,
    RunDiff,
    WorkspaceDiff,
    WorkspaceObservation,
)
from ...domain.run import RunId
from ...domain.session import Session
from ._workspace import GitWorkspace

_logger = logging.getLogger(__name__)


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


class WorkspaceChangeObserver:
    def __init__(
        self,
        attach: Callable[[RunId, Session], AbstractAsyncContextManager[GitWorkspace]],
        record: Callable[[RunId, WorkspaceObservation], Awaitable[None]],
    ) -> None:
        self._attach = attach
        self._record = record

    @asynccontextmanager
    async def open(self, run_id: RunId, session: Session) -> AsyncGenerator[None]:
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
            try:
                yield
            finally:
                _logger.debug("workspace.closing run=%s", run_id.value)
                for slug, base in workspace.baselines.items():
                    # A repository first opened during the run started at its baseline.
                    started = monotonic()
                    _logger.debug(
                        "workspace.diff.started run=%s repository=%s",
                        run_id.value,
                        slug,
                    )
                    try:
                        await self._record_changes(
                            run_id, workspace, slug, base, starts.get(slug, base)
                        )
                    finally:
                        _logger.debug(
                            "workspace.diff.finished run=%s repository=%s elapsed=%.3fs",
                            run_id.value,
                            slug,
                            monotonic() - started,
                        )

        _logger.debug("workspace.closed run=%s", run_id.value)

    async def _record_changes(
        self,
        run_id: RunId,
        workspace: GitWorkspace,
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
