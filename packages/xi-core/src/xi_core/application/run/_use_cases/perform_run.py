from collections.abc import Callable

from ....domain.run import RunId, RunRepository
from .._agent import CodingAgent, InferenceRequest
from .._tool_executions import ToolExecutions
from .begin_next_run import StartedRun


class PerformRun:
    def __init__(
        self,
        runs: RunRepository,
        agent: CodingAgent,
        tool_executions: Callable[[RunId], ToolExecutions],
    ) -> None:
        self._runs = runs
        self._agent = agent
        self._tool_executions = tool_executions

    async def execute(self, started: StartedRun) -> str | None:
        run = await self._runs.get(started.run.id)
        if run is None:
            raise RuntimeError("An executing run must still exist.")
        if run.status != "running":
            return None
        async with self._tool_executions(run.id) as executions:
            return await self._agent.infer(
                InferenceRequest(
                    run.id,
                    run.session_id,
                    run.initial_instruction.prompt,
                    tuple(
                        repo.slug for repo in started.session.environment.repositories
                    ),
                    tuple(await self._runs.previous(run)),
                    started.session.environment.https_hosts,
                ),
                executions,
            )
