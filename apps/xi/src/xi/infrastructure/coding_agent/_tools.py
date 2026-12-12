import json
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, ClassVar, Literal

from agent import current_tool_execution
from agent.exceptions import ToolError

from ...application.workspace import ExecuteWorkspaceCommand
from ...domain.run import RunId
from ...domain.tool_execution import ToolExecutionId
from ._command_output import CommandOutputExcerpt


@dataclass(frozen=True, slots=True)
class CodingTools:
    detail_formats: ClassVar[dict[str, Literal["patch", "process"]]] = {
        "shell": "process",
        "apply_patch": "patch",
    }
    workspace_command: ExecuteWorkspaceCommand

    def for_run(self, run_id: RunId) -> Sequence[Callable[..., Any]]:
        return (_RunTools(run_id, self.workspace_command).shell,)


@contextmanager
def _tool_failure() -> Generator[None]:
    """Deliver a rejected workspace operation to the model as a tool result."""
    try:
        yield
    except (ValueError, RuntimeError) as error:
        raise ToolError(str(error)) from error


@dataclass(frozen=True, slots=True)
class _RunTools:
    _run_id: RunId
    _workspace_command: ExecuteWorkspaceCommand

    async def shell(
        self,
        command: str,
        repository: str | None = None,
    ) -> dict[str, str | int | None]:
        """Execute a shell command only inside the session's VM."""
        execution = current_tool_execution()

        async def progress(stdout: str, stderr: str) -> None:
            await execution.report_progress({"stdout": stdout, "stderr": stderr})

        excerpt = CommandOutputExcerpt()
        with _tool_failure():
            output = await self._workspace_command.execute(
                self._run_id,
                ToolExecutionId(execution.execution_id),
                command,
                repository,
                receive_output=excerpt.receive,
                report_output=progress,
            )
        result = excerpt.render(output)
        if output.status != "exited":
            raise ToolError(json.dumps(result, ensure_ascii=False))
        return result
