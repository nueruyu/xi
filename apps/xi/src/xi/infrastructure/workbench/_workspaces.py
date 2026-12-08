from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Generic, TypeVar

from xi_sandbox import Sandbox, SandboxConfig, SandboxManager

from ...domain.run import RunId
from ...domain.session import Session, SessionId

T = TypeVar("T")


class MicrosandboxWorkspaces(Generic[T]):
    def __init__(
        self,
        root: Path,
        prepare: Callable[
            [Sandbox, Path, Session, RunId | None], AbstractAsyncContextManager[T]
        ],
        *,
        https_environment: Callable[[str], dict[str, str]] | None = None,
    ) -> None:
        self._sandboxes = SandboxManager(
            root, name_prefix="xi-session-", https_environment=https_environment
        )
        self._prepare = prepare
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
        await self._sandboxes.delete(session_id.value)

    @asynccontextmanager
    async def open(
        self, session: Session, *, run_id: RunId | None = None
    ) -> AsyncGenerator[T]:
        name = session.id.value
        config = SandboxConfig(
            image=session.environment.image, https_hosts=session.https_hosts
        )
        async with (
            self._sandboxes.open(
                name, config, initial_https_hosts=session.environment.https_hosts
            ) as sandbox,
            self._prepare(
                sandbox, self._sandboxes.directory(name), session, run_id
            ) as workspace,
        ):
            yield workspace
