from abc import ABC, abstractmethod
from collections.abc import Sequence

from ._dto import TomlEditDTO


class ConfigDocumentEditor(ABC):
    @abstractmethod
    def edit(self, text: str, edits: Sequence[TomlEditDTO]) -> str: ...
