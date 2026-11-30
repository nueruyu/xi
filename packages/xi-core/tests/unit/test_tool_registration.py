from typing import Any

import pytest
from pydantic_ai import FunctionToolset
from pydantic_ai.exceptions import UserError
from xi_core.application.tool_execution import ToolRegistration
from xi_core.domain.tool_execution import ToolConcurrency
from xi_core.infrastructure.pydantic_agent._tool_execution import register_tool


def test_registration_requires_concurrency_and_preserves_the_original_tool() -> None:
    def edit() -> str:
        return "done"

    toolset: FunctionToolset[object] = FunctionToolset()
    incomplete: dict[str, Any] = {}
    with pytest.raises(TypeError, match="concurrency"):
        register_tool(toolset, "edit", edit, **incomplete)
    assert not toolset.tools
    register_tool(
        toolset, "edit", edit, concurrency=ToolConcurrency.EXCLUSIVE_WORKSPACE
    )
    with pytest.raises(UserError, match="conflicts"):
        register_tool(toolset, "edit", edit, concurrency=ToolConcurrency.INDEPENDENT)
    tool = toolset.tools["edit"]
    assert tool.function is edit
    assert tool.metadata == {
        "xi_registration": ToolRegistration("edit", ToolConcurrency.EXCLUSIVE_WORKSPACE)
    }
