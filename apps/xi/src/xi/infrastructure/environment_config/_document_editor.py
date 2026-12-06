from collections.abc import Sequence

from xi_config import TomlEdit, edit_toml

from ...application.environment_config import ConfigDocumentEditor, TomlEditDTO


class TomlConfigDocumentEditor(ConfigDocumentEditor):
    def edit(self, text: str, edits: Sequence[TomlEditDTO]) -> str:
        return edit_toml(
            text, [TomlEdit(edit.op, edit.path, edit.value) for edit in edits]
        )
