from dataclasses import dataclass

from ...domain.session import RunId


@dataclass(frozen=True, slots=True)
class RunEvent:
    run_id: RunId
    kind: str
    text: str = ""
    detail: str | None = None
    repository: str | None = None
    id: int = 0
