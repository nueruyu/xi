import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import partial
from typing import TypeVar
from uuid import uuid4

from ....domain.run import RunId
from ....domain.tool_execution import (
    ToolCallReference,
    ToolConcurrency,
    ToolExecution,
    ToolExecutionId,
    ToolExecutionRepository,
)
from ..._cancellation import complete_before_cancellation
from .._tool_execution_recorder import ToolExecutionRecorder
from .._tool_execution_runtime import ToolExecutionRuntime

ToolResult = TypeVar("ToolResult")

_INITIAL_WAIT_SECONDS = 10.0
_log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ToolRegistration:
    name: str
    concurrency: ToolConcurrency


class SubmitToolExecution:
    def __init__(
        self,
        repository: ToolExecutionRepository,
        runtime: ToolExecutionRuntime,
        recorder: ToolExecutionRecorder,
    ) -> None:
        self._repository = repository
        self._runtime = runtime
        self._recorder = recorder

    async def execute(
        self,
        run_id: RunId,
        call_id: str,
        registration: ToolRegistration,
        arguments: str,
        action: Callable[[ToolExecutionId], Awaitable[ToolResult]],
        *,
        describe_result: Callable[[ToolResult], str] = str,
    ) -> ToolExecution:
        execution = ToolExecution(
            ToolExecutionId(uuid4().hex), registration.name, registration.concurrency
        )
        call = ToolCallReference(
            call_id=call_id, name=registration.name, execution_id=execution.id
        )
        async with self._runtime.registration(run_id, call):
            try:
                await complete_before_cancellation(
                    self._recorder.launch(run_id, call, arguments, execution)
                )
            except asyncio.CancelledError:
                if self._repository.get(execution.id) is not None:
                    await complete_before_cancellation(
                        self._recorder.finish(
                            run_id, call, "cancelled", "Tool execution was cancelled."
                        )
                    )
                raise
            work = partial(
                self._execute, run_id, call, execution, action, describe_result
            )
            try:
                self._runtime.submit(execution.id, work)
            except Exception as error:
                await complete_before_cancellation(
                    self._recorder.finish(run_id, call, "failed", str(error))
                )
                raise
        await self._runtime.wait_first((execution.id,), _INITIAL_WAIT_SECONDS)
        return self._repository.require(execution.id)

    async def _execute(
        self,
        run_id: RunId,
        call: ToolCallReference,
        execution: ToolExecution,
        action: Callable[[ToolExecutionId], Awaitable[ToolResult]],
        describe_result: Callable[[ToolResult], str],
    ) -> object:
        try:
            async with self._runtime.workspace_access(run_id, execution.concurrency):
                await self._recorder.start(run_id, call, execution)
                result = await action(execution.id)
        except asyncio.CancelledError as error:
            await complete_before_cancellation(
                self._recorder.finish(
                    run_id,
                    call,
                    "cancelled",
                    str(error) or "Tool execution was cancelled.",
                )
            )
            raise
        except Exception as error:
            await complete_before_cancellation(
                self._recorder.finish(
                    run_id, call, "failed", str(error) or type(error).__name__
                )
            )
            raise
        try:
            detail = describe_result(result)
        except Exception as error:
            _log.warning("Tool result formatting failed (%s)", type(error).__name__)
            detail = "Tool completed. Result details were unavailable."
        await complete_before_cancellation(
            self._recorder.finish(run_id, call, "completed", detail)
        )
        return result
