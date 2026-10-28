from unittest.mock import MagicMock

from sefia.inference import Capability
from sefia.tool_collectors import DefaultToolCollector
from xi_core.coding import CodingService
from xi_core.environment import Environment
from xi_core.shell import Shell
from xi_core.workspace import Workspace


def test_coding_service_grants_only_shell_execute() -> None:
    environment = MagicMock(spec=Environment)
    shell = Shell(environment, Workspace("/task"))
    service = CodingService(shell)

    registry = DefaultToolCollector().collect([Capability(service, None)])
    tools = registry.get_all()

    assert len(tools) == 1
    tool = tools[0]
    assert tool.function == shell.execute
    definition = tool.definition()
    assert set(definition.parameters["properties"]) == {"command"}
    assert definition.parameters["required"] == ["command"]
