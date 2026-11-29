import asyncio
import codecs
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Literal
from uuid import uuid4

from ...application.workspace import CommandOutput, CommandOutputChunk

ShellReply = dict[str, str | int]


@dataclass
class _Stream:
    pending: bytearray = field(default_factory=bytearray)
    delivered: int = 0

    def read(self) -> str:
        text, consumed = codecs.utf_8_decode(bytes(self.pending), "replace", False)
        del self.pending[:consumed]
        self.delivered += len(text)
        return text


class ShellSession:
    """Keep one command and its repository-scoped GitHub relay alive across waits."""

    def __init__(self) -> None:
        self._task: asyncio.Future[CommandOutput] | None = None
        self._id = ""
        self._stdout = _Stream()
        self._stderr = _Stream()
        self.progress_target: tuple[str, str] | None = None

    def _receive(self, stream: Literal["stdout", "stderr"], chunk: bytes) -> None:
        target = self._stdout if stream == "stdout" else self._stderr
        target.pending.extend(chunk)

    async def start(
        self,
        execute: Callable[[CommandOutputChunk], Awaitable[CommandOutput]],
        wait_ms: int,
        call_id: str,
    ) -> ShellReply:
        if self._task is not None:
            raise ValueError(
                f"Collect the previous command with shell_wait({self._id!r})."
            )
        self._id = uuid4().hex
        self._stdout, self._stderr = _Stream(), _Stream()
        self._task = asyncio.ensure_future(execute(self._receive))
        return await self._wait(wait_ms, "shell", call_id)

    async def poll(self, session_id: str, wait_ms: int, call_id: str) -> ShellReply:
        if self._task is None or session_id != self._id:
            raise ValueError("Unknown shell session for this run.")
        return await self._wait(wait_ms, "shell_wait", call_id)

    async def _wait(self, wait_ms: int, name: str, call_id: str) -> ShellReply:
        task = self._task
        assert task is not None
        self.progress_target = (name, call_id)
        try:
            done, _ = await asyncio.wait({task}, timeout=wait_ms / 1000)
            if done:
                self._task = None
                result = task.result()
                return {
                    "stdout": result.stdout[self._stdout.delivered :],
                    "stderr": result.stderr[self._stderr.delivered :],
                    "exit_code": result.exit_code,
                }
            return {
                "session_id": self._id,
                "stdout": self._stdout.read(),
                "stderr": self._stderr.read(),
            }
        finally:
            self.progress_target = None

    async def close(self) -> None:
        task = self._task
        if task is not None:
            task.cancel()
            self._task = None
            with suppress(asyncio.CancelledError):
                await task
