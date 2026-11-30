from ....domain.run import RunRepository
from ..._cancellation import complete_before_cancellation
from .._agent import CodingAgent, InferenceRequest
from .._tool_execution_service import ToolExecutionService
from .begin_next_run import StartedRun


class PerformRun:
    def __init__(
        self,
        runs: RunRepository,
        agent: CodingAgent,
        executions: ToolExecutionService,
    ) -> None:
        self._runs = runs
        self._agent = agent
        self._executions = executions

    async def execute(self, started: StartedRun) -> str | None:
        run = await self._runs.get(started.run.id)
        if run is None:
            raise RuntimeError("An executing run must still exist.")
        if run.status != "running":
            return None
        try:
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
                self._executions,
            )
        finally:
            await complete_before_cancellation(self._executions.stop(run.id))
