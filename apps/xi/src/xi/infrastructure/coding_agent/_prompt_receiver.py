from collections.abc import Sequence

from agent import UserPrompt, UserPromptReceiver

from ...application.run import ListPendingInstructions
from ...domain.run import RunId


class XiUserPromptReceiver(UserPromptReceiver):
    def __init__(self, run_id: RunId, pending: ListPendingInstructions) -> None:
        self._run_id = run_id
        self._pending = pending

    async def receive(self) -> Sequence[UserPrompt]:
        return tuple(
            UserPrompt(instruction.id.value, instruction.prompt)
            for instruction in await self._pending.execute(self._run_id)
        )
