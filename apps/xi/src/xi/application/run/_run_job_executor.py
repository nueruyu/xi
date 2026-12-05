import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import (
    AbstractAsyncContextManager,
    AbstractContextManager,
    AsyncExitStack,
)

from ...domain.run import ExecutionResult, RunId, RunRepository
from ...domain.session import Session, SessionId
from ...domain.session_job import SessionJob
from ..session_job import JobControl, JobResult
from ._use_cases.begin_run import StartedRun

_logger = logging.getLogger(__name__)
_RUN_RETRY_INTERVAL = 0.25

OpenWorkspace = Callable[[RunId, Session], AbstractAsyncContextManager[None]]
WorkspaceOpening = Callable[[SessionId, RunId], AbstractContextManager[None]]
Perform = Callable[[StartedRun], Awaitable[str | None]]


class _RunExecution:
    def __init__(
        self,
        started: StartedRun,
        runs: RunRepository,
        open_workspace: OpenWorkspace,
        workspace_opening: WorkspaceOpening,
        perform: Perform,
    ) -> None:
        self._closing_workspace = False
        self.result = asyncio.create_task(
            self._execute(started, runs, open_workspace, workspace_opening, perform)
        )

    def stop(self) -> None:
        if (
            not self._closing_workspace
            and not self.result.done()
            and not self.result.cancelling()
        ):
            self.result.cancel()

    async def _execute(
        self,
        started: StartedRun,
        runs: RunRepository,
        open_workspace: OpenWorkspace,
        workspace_opening: WorkspaceOpening,
        perform: Perform,
    ) -> str | None:
        run = await runs.get(started.run.id)
        if run is None or run.status != "running":
            return None
        async with AsyncExitStack() as stack:
            with workspace_opening(started.session.id, run.id):
                await stack.enter_async_context(open_workspace(run.id, started.session))
            try:
                return await perform(started)
            finally:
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


class RunJobExecutor:
    def __init__(
        self,
        runs: RunRepository,
        begin: Callable[[SessionId, RunId], Awaitable[StartedRun | None]],
        open_workspace: OpenWorkspace,
        workspace_opening: WorkspaceOpening,
        perform: Perform,
        finish: Callable[[RunId, ExecutionResult, str], Awaitable[None]],
        stop: Callable[[str, str], Awaitable[None]],
        cancel_queued: Callable[[str, str], Awaitable[None]],
    ) -> None:
        self._runs = runs
        self._begin = begin
        self._open_workspace = open_workspace
        self._workspace_opening = workspace_opening
        self._perform = perform
        self._finish = finish
        self._stop = stop
        self._cancel_queued = cancel_queued

    async def execute(self, job: SessionJob, control: JobControl) -> JobResult:
        run_id = job.operation.run_id
        while True:
            if control.shutting_down:
                return JobResult("interrupted")
            try:
                if control.cancelled.is_set():
                    run = await self._runs.get_in_session(job.session_id, run_id)
                    if run is not None and run.status == "queued":
                        await self._cancel_queued(job.session_id.value, run_id.value)
                    return JobResult("cancelled")
                started = await self._begin(job.session_id, run_id)
                if started is not None:
                    break
                run = await self._runs.get_in_session(job.session_id, run_id)
                if run is None or run.status != "queued":
                    return JobResult("cancelled")
            except Exception:
                _logger.exception("Could not begin run %s", run_id.value)
            # Keep the same job claimed while a reservation is being retried.
            await asyncio.sleep(_RUN_RETRY_INTERVAL)

        execution = _RunExecution(
            started,
            self._runs,
            self._open_workspace,
            self._workspace_opening,
            self._perform,
        )
        cancelled = asyncio.create_task(control.cancelled.wait())
        try:
            await asyncio.wait(
                (execution.result, cancelled), return_when=asyncio.FIRST_COMPLETED
            )
            if cancelled.done() and not execution.result.done():
                if not control.shutting_down:
                    try:
                        await self._stop(job.session_id.value, run_id.value)
                    except Exception:
                        _logger.exception(
                            "Could not request stop for run %s", run_id.value
                        )
                execution.stop()
            await asyncio.gather(execution.result, return_exceptions=True)
        finally:
            cancelled.cancel()
            await asyncio.gather(cancelled, return_exceptions=True)

        result, text = _task_outcome(run_id, execution.result)
        while True:
            try:
                await self._finish(run_id, result, text)
            except Exception:
                _logger.exception("Could not settle run %s", run_id.value)
                if control.shutting_down:
                    raise
                await asyncio.sleep(_SETTLEMENT_RETRY_INTERVAL)
            else:
                break

        run = await self._runs.get(run_id)
        if run is not None and run.status == "stopped":
            return JobResult("cancelled")
        return JobResult(result, None if result == "completed" else text)
