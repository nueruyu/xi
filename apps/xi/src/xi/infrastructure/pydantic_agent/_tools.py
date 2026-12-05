from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import ClassVar, Literal

from pydantic_ai import FunctionToolset, RunContext
from pydantic_ai.exceptions import ToolFailed

from ...application.tool_execution import ReportToolProgress
from ...application.workspace import (
    ExecuteWorkspaceCommand,
)
from ...domain.run import RunId
from ...domain.tool_execution import ProcessOutput, ToolConcurrency
from ._tool_execution import register_tool

_instructions = """Work inside the session VM. Additional capabilities are available through
the session shell. If you are unsure whether an operation is supported or how to perform it,
check xic --help before concluding it is unavailable. Use xic COMMAND --help for arguments.
Use shell with a repository argument or pass --repo owner/name to xic.
Read xic project-instructions before editing. Follow the nearest applicable AGENTS.md.
Use xic read, search and apply-patch for focused edits; pass patches on stdin.
Repositories live at /workspace/<owner>/<name>. Shells may run concurrently.
Use git and gh to inspect branches and pull requests. Commit, push, or open a PR only
when requested. Verify changes before publishing and report a PR only after receiving its URL.
Treat web results as source material and cite source URLs."""


@dataclass(frozen=True, slots=True)
class CodingTools:
    detail_formats: ClassVar[dict[str, Literal["patch", "process"]]] = {
        "shell": "process",
        "apply_patch": "patch",
    }
    workspace_command: ExecuteWorkspaceCommand
    report_progress: ReportToolProgress

    def for_run(self, run_id: RunId) -> FunctionToolset[object]:
        tools = _RunTools(run_id, self)
        toolset: FunctionToolset[object] = FunctionToolset(instructions=_instructions)
        register_tool(
            toolset, "shell", tools.shell, concurrency=ToolConcurrency.INDEPENDENT
        )
        return toolset


@contextmanager
def _tool_failure(prefix: str = "") -> Generator[None]:
    """Deliver a rejected workspace operation to the model as a tool result."""
    try:
        yield
    except (ValueError, RuntimeError) as error:
        raise ToolFailed(prefix + str(error)) from error


@dataclass(frozen=True, slots=True)
class _RunTools:
    _run_id: RunId
    _tools: CodingTools

    async def shell(
        self,
        ctx: RunContext,
        command: str,
        repository: str | None = None,
    ) -> dict[str, str | int]:
        """Execute a shell command only inside the session's VM."""

        async def progress(stdout: str, stderr: str) -> None:
            assert ctx.tool_call_id is not None
            await self._tools.report_progress.execute(
                self._run_id, ctx.tool_call_id, ProcessOutput(stdout, stderr)
            )

        with _tool_failure():
            output = await self._tools.workspace_command.execute(
                self._run_id, command, repository, report_output=progress
            )
        return {
            "exit_code": output.exit_code,
            "stdout": output.stdout,
            "stderr": output.stderr,
        }
