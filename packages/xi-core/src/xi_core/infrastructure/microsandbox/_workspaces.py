import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Generic, TypeVar

from ...domain.run import RunId
from ...domain.session import Session, SessionId
from ...environment import Environment
from ._session_sandbox import STOP_TIMEOUT, SessionSandbox

T = TypeVar("T")


class MicrosandboxWorkspaces(Generic[T]):
    def __init__(
        self,
        root: Path,
        prepare: Callable[
            [Environment, Path, Session, RunId | None], AbstractAsyncContextManager[T]
        ],
        *,
        https_environment: Callable[[str], dict[str, str]] | None = None,
    ) -> None:
        self._root = root
        self._prepare = prepare
        self._https_environment = https_environment
        self._attached: dict[RunId, T] = {}
        self._reserved: set[RunId] = set()

    def attached(self, run_id: RunId) -> T:
        try:
            return self._attached[run_id]
        except KeyError as error:
            raise RuntimeError("This run has no active workspace.") from error

    @asynccontextmanager
    async def attach(self, run_id: RunId, session: Session) -> AsyncGenerator[T]:
        if run_id in self._reserved:
            raise RuntimeError("This run already has an active workspace.")
        self._reserved.add(run_id)
        try:
            async with self.open(session, run_id=run_id) as workspace:
                self._attached[run_id] = workspace
                try:
                    yield workspace
                finally:
                    del self._attached[run_id]
        finally:
            self._reserved.remove(run_id)

    async def delete(self, session_id: SessionId) -> None:
        await SessionSandbox(self._root, session_id).delete()

    @asynccontextmanager
    async def open(
        self, session: Session, *, run_id: RunId | None = None
    ) -> AsyncGenerator[T]:
        vm = SessionSandbox(self._root, session.id)
        boot = asyncio.create_task(vm.start(session, self._https_environment))
        try:
            sandbox = await asyncio.shield(boot)
        except asyncio.CancelledError:
            # Native boot may still return an owned VM after cancellation.
            sandbox = await boot
            await sandbox.stop(timeout=STOP_TIMEOUT)
            raise

        try:
            async with self._prepare(
                Environment(sandbox, vm.bridge_socket), vm.directory, session, run_id
            ) as workspace:
                yield workspace
        finally:
            # The native SDK may return a Future. Keep shutdown alive on cancellation.
            shutdown = asyncio.ensure_future(sandbox.stop(timeout=STOP_TIMEOUT))
            try:
                await asyncio.shield(shutdown)
            except asyncio.CancelledError:
                await shutdown
                raise
