from collections.abc import AsyncGenerator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Generic, TypeVar

from xi_core.domain.run import RunId
from xi_core.domain.session import Session, SessionId
from xi_sandbox import PersistentSandbox
from xi_sandbox.environment import Environment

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

    def _sandbox(self, session_id: SessionId) -> PersistentSandbox:
        return PersistentSandbox(
            self._root / session_id.value, f"xi-session-{session_id.value}"
        )

    async def delete(self, session_id: SessionId) -> None:
        await self._sandbox(session_id).delete()

    @asynccontextmanager
    async def open(
        self, session: Session, *, run_id: RunId | None = None
    ) -> AsyncGenerator[T]:
        vm = self._sandbox(session.id)
        async with (
            vm.open(
                image=session.environment.image,
                initial_https_hosts=session.environment.https_hosts,
                https_hosts=session.https_hosts,
                https_environment=self._https_environment,
            ) as environment,
            self._prepare(environment, vm.directory, session, run_id) as workspace,
        ):
            yield workspace
