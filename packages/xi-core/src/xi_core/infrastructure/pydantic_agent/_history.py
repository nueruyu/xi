import asyncio
import shutil
from contextlib import suppress
from pathlib import Path

from pydantic_ai.messages import ModelMessage
from pydantic_ai_harness import StepPersistence
from pydantic_ai_harness.step_persistence import SqliteStepStore

from ...domain.run import RunId
from ...domain.session import SessionId


class PydanticStepHistory:
    def __init__(self, root: Path) -> None:
        self._root = root

    async def resume(
        self, session_id: SessionId, previous_run_ids: tuple[RunId, ...]
    ) -> tuple[list[ModelMessage] | None, StepPersistence]:
        store = self._store(session_id)
        for run_id in previous_run_ids:
            snapshot = await store.latest_snapshot(run_id=run_id.value)
            if snapshot is not None:
                return list(snapshot.messages), StepPersistence(store=store)
        return None, StepPersistence(store=store)

    def _store(self, session_id: SessionId) -> SqliteStepStore:
        directory = self._root / session_id.value
        directory.mkdir(parents=True, exist_ok=True)
        return SqliteStepStore(database=directory / "steps.sqlite3")

    async def delete(self, session_id: SessionId) -> None:
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, self._root / session_id.value)
