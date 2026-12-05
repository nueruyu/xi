from dataclasses import dataclass

from .exceptions import ContextBudgetError


@dataclass(frozen=True, slots=True)
class ContextBudget:
    context_window: int
    reserved_tokens: int = 0

    def __post_init__(self) -> None:
        if self.reserved_tokens < 0 or self.context_window <= self.reserved_tokens:
            raise ValueError("The context window must exceed the reserved tokens.")

    @property
    def available_tokens(self) -> int:
        return self.context_window - self.reserved_tokens

    def allows(self, content: str) -> bool:
        # UTF-8 bytes are a conservative estimate, not provider token accounting.
        return len(content.encode("utf-8")) <= self.available_tokens

    def require(self, content: str) -> None:
        self.require_bytes(len(content.encode("utf-8")))

    def require_bytes(self, estimated_tokens: int) -> None:
        if estimated_tokens > self.available_tokens:
            raise ContextBudgetError(
                f"Estimated context size {estimated_tokens} exceeds the input "
                f"budget of {self.available_tokens}. No history was discarded."
            )
