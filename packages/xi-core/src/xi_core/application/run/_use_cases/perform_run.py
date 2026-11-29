from ....domain.run import RunRepository
from ... import TransactionScope
from .._agent import CodingAgent, InferenceRequest
from .._observations import RecordObservation
from .._query_service import ReadToolExecutions
from .._tool_execution_service import ToolExecutionService
from .begin_next_run import StartedRun


class PerformRun:
    def __init__(
        self,
        runs: RunRepository,
        agent: CodingAgent,
        transaction: TransactionScope,
        record: RecordObservation,
        read_tools: ReadToolExecutions,
    ) -> None:
        self._runs = runs
        self._agent = agent
        self._transaction = transaction
        self._record = record
        self._read_tools = read_tools

    async def execute(self, started: StartedRun) -> str | None:
        run = await self._runs.get(started.run.id)
        if run is None:
            raise RuntimeError("An executing run must still exist.")
        if run.status != "running":
            return None
        async with ToolExecutionService.open(
            run.id, self._runs, self._transaction, self._record, self._read_tools
        ) as executions:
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
