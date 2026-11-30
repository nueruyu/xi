from collections.abc import Callable, Coroutine
from typing import Any

from ....domain.run import RunId, RunRepository
from ..._cancellation import complete_before_cancellation
from .._agent import CodingAgent, InferenceRequest
from .begin_next_run import StartedRun


class PerformRun:
    def __init__(
        self,
        runs: RunRepository,
        agent: CodingAgent,
        stop_tools: Callable[[RunId], Coroutine[Any, Any, None]],
    ) -> None:
        self._runs = runs
        self._agent = agent
        self._stop_tools = stop_tools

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
                    web_research=started.session.web_research,
                )
            )
        finally:
            await complete_before_cancellation(self._stop_tools(run.id))
