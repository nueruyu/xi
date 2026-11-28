from unittest.mock import AsyncMock, MagicMock

import pytest
from xi_core.environment import CommandResult, Environment
from xi_core.shell import Shell, ShellResult
from xi_core.workspace import Workspace


@pytest.mark.parametrize("command", ["", "cd / && printf test", "x" * 10000])
async def test_shell_uses_existing_environment(command: str) -> None:
    environment = MagicMock(spec=Environment)
    result = CommandResult(7, b"out\xff", b"err")
    environment.execute = AsyncMock(return_value=result)
    shell = Shell(environment, Workspace("/task/work"), timeout=2)
    assert await shell.execute(command) == ShellResult(7, "out�", "err")
    environment.execute.assert_awaited_once_with(
        ["sh", "-c", command], cwd="/task/work", timeout=2, on_output=None
    )
