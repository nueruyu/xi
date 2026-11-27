import asyncio
import logging

from xi_core.application.run import FinishRun, StartedRun
from xi_core.domain.run import RunId

from ._composition import AppContainer

_logger = logging.getLogger(__name__)


async def _settle_completed(
    tasks: dict[RunId, asyncio.Task[str | None]], finish: FinishRun
) -> None:
    for run_id, task in tuple(tasks.items()):
        if not task.done():
            continue
        try:
            try:
                output = task.result()
            except asyncio.CancelledError:
                await finish.execute(
                    run_id, "interrupted", "Execution was interrupted."
                )
            except Exception as error:
                _logger.exception("Run %s failed", run_id.value)
                await finish.execute(run_id, "failed", str(error))
            else:
                if output is None:
                    await finish.execute(
                        run_id, "interrupted", "Stopped before execution."
                    )
                else:
                    await finish.execute(run_id, "completed", output)
        except Exception:
            _logger.exception("Could not settle run %s", run_id.value)
        else:
            del tasks[run_id]


async def _execute_in_workspace(
    container: AppContainer, started: StartedRun
) -> str | None:
    run = await container.run_repository.get(started.run.id)
    if run is None or run.status != "running":
        return None
    async with container.open_workspace(run.id, started.session):
        return await container.perform_run.execute(started)


async def run_worker(container: AppContainer) -> None:
    tasks: dict[RunId, asyncio.Task[str | None]] = {}
    try:
        while True:
            await _settle_completed(tasks, container.finish_run)
            try:
                if tasks:
                    for run_id in await container.run_repository.stop_requested():
                        task = tasks.get(run_id)
                        if (
                            task is not None
                            and not task.done()
                            and not task.cancelling()
                        ):
                            task.cancel()
                while (started := await container.begin_next_run.execute()) is not None:
                    tasks[started.run.id] = asyncio.create_task(
                        _execute_in_workspace(container, started)
                    )
            except Exception:
                _logger.exception("The xi run worker could not process the queue")
            await asyncio.sleep(0.25)
    finally:
        for task in tasks.values():
            if not task.done() and not task.cancelling():
                task.cancel()
        await asyncio.gather(*tasks.values(), return_exceptions=True)
        await _settle_completed(tasks, container.finish_run)
