from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UserPrompt:
    id: str
    content: str


class UserPromptReceiver(ABC):
    @abstractmethod
    async def receive(self) -> Sequence[UserPrompt]:
        """Return currently available prompts without waiting for new input."""
        ...
