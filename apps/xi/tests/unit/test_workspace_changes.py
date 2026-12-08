import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock

import pytest
from xi.application.run import (
    DiffSummary,
    DiffUnavailable,
    RunDiff,
    WorkspaceDiff,
)
from xi.domain.run import RunId
from xi.domain.session import Session
from xi.infrastructure.workbench import GitWorkspace, WorkspaceChangeObserver
from xi_git import DiffStat


def capture(workspace: Mock):
    run = RunId("run")
    session = Mock(spec=Session)
    record = AsyncMock()

    @asynccontextmanager
    async def attach(owner: RunId, selected: Session) -> AsyncGenerator[GitWorkspace]:
        assert owner == run and selected is session
        yield workspace

    return WorkspaceChangeObserver(attach, record).open(run, session), record


@pytest.mark.parametrize("fails", ["start", "end", "session", "run"])
async def test_failed_comparison_preserves_the_other_scope(fails: str) -> None:
    repo = "example/one"
    workspace = Mock(spec=GitWorkspace, baselines={repo: "base"})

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
    observations = [call.args[1] for call in record.await_args_list]
    assert len(observations) == 2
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
    workspace = Mock(spec=GitWorkspace, baselines=baselines)
    workspace.snapshot.return_value = "end"
    workspace.diff.return_value = patch
    scope, record = capture(workspace)
    async with scope:
        baselines[repo] = "base"

    workspace.diff.assert_awaited_once_with(repo, "base", "end")
    observations = [call.args[1] for call in record.await_args_list]
    if isinstance(patch, DiffStat):
        assert observations == [
            DiffSummary(repo, patch.text),
            DiffSummary(repo, patch.text, run_only=True),
        ]
    else:
        assert observations == [WorkspaceDiff(repo, patch), RunDiff(repo, None)]


@pytest.mark.parametrize("close_fails", [False, True])
async def test_workspace_close_diagnostics_cover_teardown(
    caplog: pytest.LogCaptureFixture, close_fails: bool
) -> None:
    caplog.set_level(logging.DEBUG, logger="xi.infrastructure.workbench")
    run = RunId("run")
    session = Mock(spec=Session)
    workspace = Mock(spec=GitWorkspace, baselines={})

    @asynccontextmanager
    async def attach(_: RunId, __: Session) -> AsyncGenerator[GitWorkspace]:
        try:
            yield workspace
        finally:
            assert "workspace.closing run=run" in caplog.messages
            assert "workspace.closed run=run" not in caplog.messages
            if close_fails:
                raise RuntimeError("teardown failed")

    scope = WorkspaceChangeObserver(attach, AsyncMock()).open(run, session)
    if close_fails:
        with pytest.raises(RuntimeError, match="teardown failed"):
            async with scope:
                pass
    else:
        async with scope:
            pass

    assert "workspace.closing run=run" in caplog.messages
    assert ("workspace.closed run=run" in caplog.messages) is not close_fails
