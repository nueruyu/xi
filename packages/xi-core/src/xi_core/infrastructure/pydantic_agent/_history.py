import asyncio
import json
import shutil
from contextlib import suppress
from pathlib import Path

from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai_harness import StepPersistence
from pydantic_ai_harness.step_persistence import SqliteStepStore

from ...domain.run import RunId, RunRepository
from ...domain.session import SessionId


class PydanticStepHistory:
    def __init__(self, root: Path, runs: RunRepository | None = None) -> None:
        self._root = root
        self._runs = runs

    async def resume(
        self, session_id: SessionId, previous_run_ids: tuple[RunId, ...]
    ) -> tuple[list[ModelMessage] | None, StepPersistence]:
        store = self._store(session_id)
        history: list[ModelMessage] = []
        missing: list[ModelRequest] = []
        for run_id in previous_run_ids:
            snapshot = await store.latest_snapshot(run_id=run_id.value)
            if snapshot is not None:
                history.extend(snapshot.messages)
                break
            if self._runs is None:
                continue
            run = await self._runs.get_in_session(session_id, run_id)
            if run is None or run.status not in {"failed", "stopped", "interrupted"}:
                continue
            instructions = [run.initial_instruction.prompt]
            instructions.extend(
                item.instruction.prompt for item in run.live_inputs if item.delivered
            )
            record = (
                f"Earlier run {run.id.value} ended with status {run.status} before a model "
                "checkpoint was saved. Its recorded instructions, in order, were: "
                + json.dumps(instructions, ensure_ascii=False)
            )
            missing.append(ModelRequest(parts=[UserPromptPart(record)]))
        # Run IDs arrive newest first. Append only the gap after the saved conversation.
        history.extend(reversed(missing))
        return history or None, StepPersistence(store=store)

    def _store(self, session_id: SessionId) -> SqliteStepStore:
        directory = self._root / session_id.value
        directory.mkdir(parents=True, exist_ok=True)
        return SqliteStepStore(database=directory / "steps.sqlite3")

    async def delete(self, session_id: SessionId) -> None:
        with suppress(FileNotFoundError):
            await asyncio.to_thread(shutil.rmtree, self._root / session_id.value)
