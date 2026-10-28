from unittest.mock import AsyncMock, MagicMock

import pytest
from sefia.inference import Capability
from sefia.pydantic import PydanticStructuredDataConverter
from sefia.tool_collectors import DefaultToolCollector
from sefios import Tools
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
        ["sh", "-c", command], cwd="/task/work", timeout=2
    )


async def test_sefia_exposes_only_shell_execute_and_serializes_result() -> None:
    class Receiver:
        _shell: Tools[Shell]

        def __init__(self, shell: Shell) -> None:
            self._shell = shell

    environment = MagicMock(spec=Environment)
    result = CommandResult(3, b"out", b"err")
    environment.execute = AsyncMock(return_value=result)
    shell = Shell(environment, Workspace("/task"))
    registry = DefaultToolCollector().collect([Capability(Receiver(shell), None)])
    tools = registry.get_all()
    assert len(tools) == 1
    tool = tools[0]
    assert tool.function == shell.execute
    definition = tool.definition()
    assert set(definition.parameters["properties"]) == {"command"}
    assert definition.parameters["required"] == ["command"]
    value: object = await tool.invoke({"command": "printf test"})
    assert value == ShellResult(3, "out", "err")
    structured = PydanticStructuredDataConverter().to_structured_data(value)
    assert structured.tree == {"exit_code": 3, "stdout": "out", "stderr": "err"}
