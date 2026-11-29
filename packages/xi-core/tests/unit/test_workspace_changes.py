from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, nullcontext
from unittest.mock import AsyncMock, Mock

import pytest
from xi_core.application.run import (
    DiffSummary,
    DiffUnavailable,
    RunDiff,
    WorkspaceDiff,
    WorkspacePreparation,
)
from xi_core.application.workspace import ObserveWorkspaceChanges, WorkspaceChanges
from xi_core.domain.run import RunId
from xi_core.domain.session import Session
from xi_core.workspace import DiffStat


def capture(workspace: Mock):
    run = RunId("run")
    session = Mock(spec=Session)
    record = AsyncMock()

    @asynccontextmanager
    async def attach(
        owner: RunId, selected: Session
    ) -> AsyncGenerator[WorkspaceChanges]:
        assert owner == run and selected is session
        yield workspace

    return ObserveWorkspaceChanges(
        attach, record, Mock(return_value=nullcontext())
    ).open(run, session), record


@pytest.mark.parametrize("fails", ["start", "end", "session", "run"])
async def test_failed_comparison_preserves_the_other_scope(fails: str) -> None:
    repo = "example/one"
    workspace = Mock(spec=WorkspaceChanges, baselines={repo: "base"})

    async def snapshot(_: str, *, run_start: bool) -> str:
        revision = "start" if run_start else "end"
        if revision == fails:
            raise ValueError(fails)
        return revision

    async def diff(_: str, before: str, after: str) -> str:
        scope = "session" if before == "base" else "run"
        if scope == fails:
            raise ValueError(fails)
        return scope

    workspace.snapshot.side_effect = snapshot
    workspace.diff.side_effect = diff
    scope, record = capture(workspace)
    async with scope:
        pass
    observations = [call.args[0].observed for call in record.await_args_list]
    assert WorkspacePreparation(ready=True) in observations
    session = (
        WorkspaceDiff(repo, "session")
        if fails in {"start", "run"}
        else DiffUnavailable(repo, fails)
    )
    run = (
        RunDiff(repo, "run")
        if fails == "session"
        else DiffUnavailable(repo, fails, run_only=True)
    )
    assert session in observations and run in observations


@pytest.mark.parametrize("patch", ["+changed", DiffStat("one file changed")])
async def test_repository_opened_during_run_reuses_its_baseline(
    patch: str | DiffStat,
) -> None:
    repo = "example/late"
    baselines: dict[str, str] = {}
    workspace = Mock(spec=WorkspaceChanges, baselines=baselines)
    workspace.snapshot.return_value = "end"
    workspace.diff.return_value = patch
    scope, record = capture(workspace)
    async with scope:
        baselines[repo] = "base"

    workspace.diff.assert_awaited_once_with(repo, "base", "end")
    observations = [call.args[0].observed for call in record.await_args_list]
    if isinstance(patch, DiffStat):
        assert observations[-2:] == [
            DiffSummary(repo, patch.text),
            DiffSummary(repo, patch.text, run_only=True),
        ]
    else:
        assert observations[-2:] == [WorkspaceDiff(repo, patch), RunDiff(repo, None)]
