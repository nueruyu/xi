import asyncio
import shutil
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path

from pydantic_ai.messages import ModelMessage
from pydantic_ai_harness import StepPersistence
from pydantic_ai_harness.step_persistence import ContinuableSnapshot, SqliteStepStore

from ...domain.session import SessionId


class _SessionStepStore(SqliteStepStore):
    def __init__(
        self,
        database: Path,
        on_snapshot: Callable[[list[ModelMessage]], Awaitable[None]] | None,
    ) -> None:
        super().__init__(database=database)
        self._on_snapshot = on_snapshot

    async def save_snapshot(self, snapshot: ContinuableSnapshot) -> None:
        await super().save_snapshot(snapshot)
        if self._on_snapshot is not None:
            await self._on_snapshot(snapshot.messages)


class PydanticStepHistory:
    def __init__(self, root: Path) -> None:
        self._root = root

    def checkpoint(
        self,
        session_id: SessionId,
        *,
        on_snapshot: Callable[[list[ModelMessage]], Awaitable[None]] | None = None,
    ) -> StepPersistence:
        directory = self._root / session_id.value
        directory.mkdir(parents=True, exist_ok=True)
        store = _SessionStepStore(directory / "steps.sqlite3", on_snapshot)
        return StepPersistence(store=store)

    async def delete(self, session_id: SessionId) -> None:
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, self._root / session_id.value)
