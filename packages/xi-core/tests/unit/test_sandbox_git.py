from unittest.mock import AsyncMock, Mock

import pytest
from xi_core.infrastructure.workbench import SandboxGitExecution
from xi_git.exceptions import OutputLimitExceeded
from xi_sandbox.environment import CommandResult, Environment
from xi_sandbox.exceptions import CommandOutputLimitExceeded, EnvironmentOperationError


async def test_git_executor_translates_only_capture_limit_errors() -> None:
    env = Mock(spec=Environment)
    env.execute = AsyncMock(
        side_effect=[
            CommandResult(0, b"\xff", b""),
            CommandOutputLimitExceeded("capture limit"),
            EnvironmentOperationError("sandbox unavailable"),
        ]
    )
    git = SandboxGitExecution(env)

    output = await git.execute(["git", "diff"], cwd="/repo", max_output_bytes=32)
    assert (output.exit_code, output.stdout, output.stderr) == (0, b"\xff", b"")
    env.execute.assert_awaited_once_with(
        ["git", "diff"], cwd="/repo", timeout=30, max_output_bytes=32
    )

    with pytest.raises(OutputLimitExceeded, match="capture limit"):
        await git.execute(["git", "diff"])

    with pytest.raises(EnvironmentOperationError, match="sandbox unavailable"):
        await git.execute(["git", "diff"])
