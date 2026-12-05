from collections.abc import Callable
from dataclasses import dataclass

from .exceptions import ContextBudgetError

_ESTIMATED_BYTES_PER_TOKEN = 3


def _estimate_tokens(content: str) -> int:
    size = len(content.encode("utf-8"))
    return (size + _ESTIMATED_BYTES_PER_TOKEN - 1) // _ESTIMATED_BYTES_PER_TOKEN


@dataclass(frozen=True, slots=True)
class ContextBudget:
    context_window: int
    reserved_tokens: int = 0
    estimator: Callable[[str], int] = _estimate_tokens

    def __post_init__(self) -> None:
        if self.reserved_tokens < 0 or self.context_window <= self.reserved_tokens:
            raise ValueError("The context window must exceed the reserved tokens.")

    @property
    def available_tokens(self) -> int:
        return self.context_window - self.reserved_tokens

    def estimate(self, content: str) -> int:
        return self.estimator(content)

    def allows(self, content: str) -> bool:
        return self.estimate(content) <= self.available_tokens

    def require(self, content: str) -> None:
        self.require_tokens(self.estimate(content))

    def require_tokens(self, estimated_tokens: int) -> None:
        if estimated_tokens > self.available_tokens:
            raise ContextBudgetError(
                f"Estimated context size {estimated_tokens} exceeds the input "
                f"budget of {self.available_tokens}."
            )
