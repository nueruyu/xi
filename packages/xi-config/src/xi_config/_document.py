from collections.abc import MutableMapping, Sequence
from dataclasses import dataclass
from typing import Literal, cast

import tomlkit
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import InlineTable

TomlValue = str | bool | list[str]


@dataclass(frozen=True, slots=True)
class TomlEdit:
    op: Literal["set", "remove"]
    path: tuple[str, ...]
    value: TomlValue | None = None


def _apply_edit(document: MutableMapping[str, object], edit: TomlEdit) -> None:
    if not edit.path or any(not key for key in edit.path):
        raise ValueError("A TOML edit needs a nonempty key path.")
    if edit.op == "set" and edit.value is None:
        raise ValueError("A set edit needs a value.")
    if edit.op == "remove" and edit.value is not None:
        raise ValueError("A remove edit cannot include a value.")
    table = document
    for key in edit.path[:-1]:
        if key not in table:
            if edit.op == "remove":
                return
            table[key] = (
                tomlkit.inline_table()
                if isinstance(table, InlineTable)
                else tomlkit.table()
            )
        child = table[key]
        if not isinstance(child, MutableMapping):
            raise ValueError(f"{key}: expected a TOML table.")
        table = cast(MutableMapping[str, object], child)
    key = edit.path[-1]
    if edit.op == "remove":
        if key in table:
            del table[key]
    else:
        table[key] = edit.value


def edit_toml(text: str, edits: Sequence[TomlEdit]) -> str:
    if not edits:
        return text
    try:
        document = tomlkit.parse(text)
        for edit in edits:
            _apply_edit(cast(MutableMapping[str, object], document), edit)
        return document.as_string()
    except TOMLKitError as error:
        raise ValueError(str(error)) from error
