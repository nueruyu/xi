from unittest.mock import AsyncMock, Mock

import pytest
from xi.application.run import LocalCommit
from xi.application.workspace import (
    ApplyWorkspacePatch,
    CommitChanges,
    ListWorkspaceFiles,
    ReadProjectInstructions,
    ReadWorkspaceFile,
    RepositoryCommitter,
    SearchWorkspaceFiles,
    WorkspaceCommit,
)
from xi.domain.run import RunId
from xi.infrastructure.workbench import GitWorkspace, WorkspaceRepositoryOperations


async def test_file_operations_resolve_the_requested_run() -> None:
    first_run = RunId("first")
    second_run = RunId("second")
    first = Mock(spec=GitWorkspace)
    second = Mock(spec=GitWorkspace)
    resolve = Mock(side_effect={first_run: first, second_run: second}.__getitem__)
    files = WorkspaceRepositoryOperations(resolve)

    first.read_file.return_value = "first contents"
    second.read_file.return_value = "second contents"
    read = ReadWorkspaceFile(files)
    assert (
        await read.execute(first_run, "owner/repo", "file", 1, 10) == "first contents"
    )
    assert (
        await read.execute(second_run, "owner/repo", "file", 2, 20) == "second contents"
    )
    first.read_file.assert_awaited_once_with("owner/repo", "file", 1, 10)
    second.read_file.assert_awaited_once_with("owner/repo", "file", 2, 20)

    first.list_files.return_value = "file"
    assert await ListWorkspaceFiles(files).execute(first_run, "owner/repo") == "file"
    first.list_files.assert_awaited_once_with("owner/repo", "**/*", 0, 80)

    second.project_instructions.return_value = "instructions"
    assert (
        await ReadProjectInstructions(files).execute(second_run, "owner/repo")
        == "instructions"
    )
    second.project_instructions.assert_awaited_once_with("owner/repo", ".")

    first.search_files.return_value = "match"
    assert (
        await SearchWorkspaceFiles(files).execute(
            first_run, "owner/repo", "query", ".", True, 5
        )
        == "match"
    )
    first.search_files.assert_awaited_once_with("owner/repo", "query", ".", True, 5)

    second.apply_patch.return_value = "applied"
    assert (
        await ApplyWorkspacePatch(files).execute(second_run, "owner/repo", "patch")
        == "applied"
    )
    second.apply_patch.assert_awaited_once_with("owner/repo", "patch")


async def test_missing_workspace_fails_before_file_access() -> None:
    resolve = Mock(side_effect=RuntimeError("This run has no active workspace."))
    files = WorkspaceRepositoryOperations(resolve)
    with pytest.raises(RuntimeError, match="no active workspace"):
        await ReadWorkspaceFile(files).execute(
            RunId("missing"), "owner/repo", "file", 1, 1
        )
    resolve.assert_called_once_with(RunId("missing"))


async def test_commit_records_result_not_workspace_state() -> None:
    run_id = RunId("run")
    workspace = Mock(spec=GitWorkspace)
    workspace.commit_changes.return_value = WorkspaceCommit("owner/repo", "a" * 40)
    resolve = Mock(return_value=workspace)
    files = WorkspaceRepositoryOperations(resolve)
    record = AsyncMock()
    assert (
        await CommitChanges(files, record).execute(
            run_id, "Owner/Repo", "message"
        )
        == "a" * 40
    )
    resolve.assert_called_once_with(run_id)
    workspace.commit_changes.assert_awaited_once_with("Owner/Repo", "message")
    record.assert_awaited_once_with(
        run_id, LocalCommit("owner/repo", "a" * 40, "message")
    )

    workspace.commit_changes.side_effect = RuntimeError("commit failed")
    record.reset_mock()
    with pytest.raises(RuntimeError, match="commit failed"):
        await CommitChanges(files, record).execute(
            run_id, "owner/repo", "message"
        )
    record.assert_not_awaited()


def test_repository_adapter_implements_the_commit_port() -> None:
    assert issubclass(WorkspaceRepositoryOperations, RepositoryCommitter)
