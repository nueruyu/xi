from dataclasses import dataclass
from typing import Generic, TypeVar

_T = TypeVar("_T", covariant=True)


@dataclass(frozen=True, slots=True)
class AgentResult(Generic[_T]):
    output: _T
    output_ids: tuple[str, ...] = ()
