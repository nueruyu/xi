from collections.abc import Awaitable, Callable

from ....domain.run import Instruction, RunId


class ListPendingInstructions:
    def __init__(
        self,
        pending_instructions: Callable[[RunId], Awaitable[list[Instruction] | None]],
    ) -> None:
        self._pending_instructions = pending_instructions

    async def execute(self, run_id: RunId) -> list[Instruction]:
        pending = await self._pending_instructions(run_id)
        if pending is None:
            raise RuntimeError("An executing run must still exist.")
        return pending
