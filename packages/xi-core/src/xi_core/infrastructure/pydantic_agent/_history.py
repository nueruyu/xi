import asyncio
import shutil
from contextlib import suppress
from pathlib import Path

from pydantic_ai_harness.step_persistence import SqliteStepStore

from ...application.sessions import ModelHistoryRemoval
from ...domain.session import SessionId


class PydanticStepHistory(ModelHistoryRemoval):
    def __init__(self, root: Path) -> None:
        self._root = root

    def store(self, session_id: SessionId) -> SqliteStepStore:
        directory = self._root / session_id.value
        directory.mkdir(parents=True, exist_ok=True)
        return SqliteStepStore(database=directory / "steps.sqlite3")

    async def delete(self, session_id: SessionId) -> None:
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, self._root / session_id.value)
