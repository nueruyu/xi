import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Literal

from xi_core.application.workspace import ReportCommandOutput
from xi_sandbox.environment import OutputChunk

_LIMIT = 2048
_INTERVAL = 1.0
_log = logging.getLogger(__name__)


@asynccontextmanager
async def command_preview(
    report: ReportCommandOutput | None,
) -> AsyncGenerator[OutputChunk | None]:
    if report is None:
        yield None
        return

    tails = {"stdout": bytearray(), "stderr": bytearray()}
    truncated: set[str] = set()
    changed = asyncio.Event()

    def receive(name: Literal["stdout", "stderr"], data: bytes) -> None:
        tail = tails[name]
        if len(tail) + len(data) > _LIMIT:
            truncated.add(name)
        tail.extend(data[-_LIMIT:])
        del tail[:-_LIMIT]
        changed.set()

    def render(name: str) -> str:
        prefix = "…\n" if name in truncated else ""
        return prefix + tails[name].decode("utf-8", errors="replace")

    async def publish() -> None:
        while True:
            await changed.wait()
            await asyncio.sleep(_INTERVAL)
            changed.clear()
            try:
                await report(render("stdout"), render("stderr"))
            except Exception:
                _log.exception("Could not update the shell output preview")

    task = asyncio.create_task(publish())
    try:
        yield receive
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
