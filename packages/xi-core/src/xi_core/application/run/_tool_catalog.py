from collections.abc import Callable, Iterator
from dataclasses import dataclass

from ...domain.tool_execution import ToolAccess


@dataclass(frozen=True, slots=True)
class ToolOperation:
    name: str
    access: ToolAccess


ToolHandler = Callable[..., object]


class ToolCatalog:
    def __init__(self, *, instructions: str | None = None) -> None:
        self.instructions = instructions
        self._tools: dict[str, tuple[ToolOperation, ToolHandler]] = {}

    def register(self, name: str, handler: ToolHandler, *, access: ToolAccess) -> None:
        if name in self._tools:
            raise ValueError(f"Tool already registered: {name}")
        self._tools[name] = (ToolOperation(name, ToolAccess(access)), handler)

    def __iter__(self) -> Iterator[tuple[ToolOperation, ToolHandler]]:
        return iter(self._tools.values())
