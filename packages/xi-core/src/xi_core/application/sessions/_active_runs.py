import asyncio
from collections.abc import Callable, Coroutine
from contextlib import suppress
from typing import Any

from ...domain.session import RunId


class ActiveRunTasks:
    """Own running agent tasks separately from the queue worker."""

    def __init__(self) -> None:
        self._tasks: dict[RunId, asyncio.Task[str]] = {}

    def cancel(self, run_id: RunId) -> None:
        task = self._tasks.get(run_id)
        if task is not None and not task.done() and not task.cancelling():
            task.cancel()

    async def execute(
        self, run_id: RunId, operation: Callable[[], Coroutine[Any, Any, str]]
    ) -> str:
        task = asyncio.create_task(operation())
        self._tasks[run_id] = task
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            # On server shutdown the worker may be cancelled before its child.
            self.cancel(run_id)
            with suppress(asyncio.CancelledError):
                await task
            raise
        finally:
            self._tasks.pop(run_id)
