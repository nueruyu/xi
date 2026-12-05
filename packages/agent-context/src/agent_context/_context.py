import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class ContextEntry:
    reference: str
    content: str


@dataclass(frozen=True, slots=True)
class Context:
    entries: tuple[ContextEntry, ...] = ()

    @property
    def text(self) -> str:
        if not self.entries:
            return ""
        return json.dumps([asdict(entry) for entry in self.entries], ensure_ascii=False)
