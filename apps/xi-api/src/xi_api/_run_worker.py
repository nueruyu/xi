import asyncio
import logging
from contextlib import AsyncExitStack

from xi_core.application.run import FinishRun, StartedRun
from xi_core.domain.run import ExecutionResult, RunId

from ._composition import AppContainer

_logger = logging.getLogger(__name__)


class _RunExecution:
    def __init__(self, container: AppContainer, started: StartedRun) -> None:
        self._closing_workspace = False
        self.result = asyncio.create_task(self._execute(container, started))

    def stop(self) -> None:
        if (
            not self._closing_workspace
            and not self.result.done()
            and not self.result.cancelling()
        ):
            self.result.cancel()

    async def _execute(
        self, container: AppContainer, started: StartedRun
    ) -> str | None:
        run = await container.run_repository.get(started.run.id)
        if run is None or run.status != "running":
            return None
        async with AsyncExitStack() as stack:
            with container.event_feed.workspace_opening(started.session.id, run.id):
                await stack.enter_async_context(
                    container.open_workspace(run.id, started.session)
                )
            try:
                return await container.perform_run.execute(started)
            finally:
                # Keep the workspace reserved until its final diff and shutdown finish.
                self._closing_workspace = True


def _task_outcome(
    run_id: RunId, task: asyncio.Task[str | None]
) -> tuple[ExecutionResult, str]:
    try:
        output = task.result()
    except asyncio.CancelledError:
        return "interrupted", "Execution was interrupted."
    except Exception as error:
        _logger.exception("Run %s failed", run_id.value)
        return "failed", str(error)
    if output is None:
        return "interrupted", "Stopped before execution."
    return "completed", output


async def _settle_completed(
    tasks: dict[RunId, _RunExecution], finish: FinishRun
) -> None:
    for run_id, execution in tuple(tasks.items()):
        if not execution.result.done():
            continue
        result, text = _task_outcome(run_id, execution.result)
        try:
            await finish.execute(run_id, result, text)
        except Exception:
            _logger.exception("Could not settle run %s", run_id.value)
        else:
            del tasks[run_id]


async def run_worker(container: AppContainer) -> None:
    tasks: dict[RunId, _RunExecution] = {}
    try:
        while True:
            await _settle_completed(tasks, container.finish_run)
            try:
                if tasks:
                    for run_id in await container.run_repository.stop_requested():
                        if (execution := tasks.get(run_id)) is not None:
                            execution.stop()
                while (started := await container.begin_next_run.execute()) is not None:
                    tasks[started.run.id] = _RunExecution(container, started)
            except Exception:
                _logger.exception("The xi run worker could not process the queue")
            await asyncio.sleep(0.25)
    finally:
        for execution in tasks.values():
            execution.stop()
        await asyncio.gather(
            *(execution.result for execution in tasks.values()), return_exceptions=True
        )
        await _settle_completed(tasks, container.finish_run)
