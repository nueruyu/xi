import asyncio
import json
from collections.abc import AsyncGenerator, Awaitable, Callable, Coroutine, Iterable
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass
from typing import Any, Literal

from ._observations import ToolProgress

ToolState = Literal["queued", "running", "completed", "failed", "cancelled"]


@dataclass
class ToolExecution:
    id: str
    name: str
    finished: asyncio.Future[None]
    state: ToolState = "running"
    preview: dict[str, str] | None = None

    def status(self) -> dict[str, object]:
        status: dict[str, object] = {
            "execution_id": self.id,
            "tool": self.name,
            "status": self.state,
        }
        if self.preview is not None:
            status["progress"] = self.preview
        return status


class ToolExecutions:
    """Own invocations in a single run, including work between model requests."""

    def __init__(
        self, on_progress: Callable[[ToolProgress], Awaitable[None]] | None = None
    ) -> None:
        self._on_progress = on_progress
        self._executions: dict[str, ToolExecution] = {}
        self._active: set[asyncio.Task[object]] = set()

    def start(
        self, id: str, name: str, action: Callable[[], Coroutine[Any, Any, object]]
    ) -> tuple[ToolExecution, asyncio.Task[object]]:
        if id in self._executions:
            raise ValueError("This execution ID was already used in this run.")
        execution = ToolExecution(id, name, asyncio.get_running_loop().create_future())
        self._executions[id] = execution

        def finished(task: asyncio.Task[object]) -> None:
            self._active.discard(task)
            execution.preview = None
            if task.cancelled():
                execution.state = "cancelled"
            elif task.exception() is not None:
                execution.state = "failed"
            else:
                execution.state = "completed"
            execution.finished.set_result(None)

        task = asyncio.create_task(action(), name=f"{name} ({id})")
        self._active.add(task)
        task.add_done_callback(finished)
        return execution, task

    def tracks(self, id: str) -> bool:
        return id in self._executions

    @asynccontextmanager
    async def acquire(self, id: str, lock: asyncio.Lock | None) -> AsyncGenerator[None]:
        execution = self._executions[id]
        execution.state = "queued"
        async with lock if lock is not None else nullcontext():
            execution.state = "running"
            yield

    async def report_progress(self, id: str, preview: dict[str, str]) -> None:
        execution = self._executions[id]
        execution.preview = preview
        if self._on_progress is not None:
            await self._on_progress(
                ToolProgress(
                    execution.name, id, json.dumps(preview, ensure_ascii=False)
                )
            )

    async def wait(
        self, ids: Iterable[str] | None, timeout: float | None
    ) -> list[dict[str, object]]:
        if ids is None:
            selected = [e for e in self._executions.values() if not e.finished.done()]
        else:
            try:
                selected = [self._executions[id] for id in dict.fromkeys(ids)]
            except KeyError as exc:
                raise ValueError("Unknown tool execution ID in this run.") from exc
        if selected:
            await asyncio.wait(
                [e.finished for e in selected],
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
        return [e.status() for e in selected]

    async def close(self) -> None:
        tasks = tuple(self._active)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
