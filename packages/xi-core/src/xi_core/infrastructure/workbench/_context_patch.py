"""Translate context-only update hunks to the unified diff consumed by Git."""

from collections.abc import Awaitable, Callable
from difflib import unified_diff

BEGIN_PATCH = "*** Begin Patch"
_END_PATCH = "*** End Patch"
_UPDATE_FILE_PREFIX = "*** Update File: "
_FORMAT = (
    "Use a unified diff with --- a/path, +++ b/path and @@ -old,count +new,count @@. "
    "In a Begin Patch envelope, use Update File and unique context around each edit."
)


def _update(source: str, lines: list[str]) -> str:
    original = source.splitlines(keepends=True)
    content = [line.removesuffix("\n").removesuffix("\r") for line in original]
    output: list[str] = []
    position = 0
    index = 0
    while index < len(lines):
        if lines[index] != "@@":
            raise ValueError(_FORMAT)
        index += 1
        before: list[str] = []
        edits: list[str] = []
        while index < len(lines) and lines[index] != "@@":
            line = lines[index]
            if not line or line[0] not in " +-":
                raise ValueError(_FORMAT)
            if line[0] in " -":
                before.append(line[1:])
            edits.append(line)
            index += 1
        if not before:
            raise ValueError(_FORMAT)
        matches = (
            start
            for start in range(position, len(original) - len(before) + 1)
            if content[start] == before[0]
            and content[start : start + len(before)] == before
        )
        start = next(matches, None)
        if start is None or next(matches, None) is not None:
            raise ValueError(
                "Patch context is missing or ambiguous. Read the file again and include more context."
            )
        output.extend(original[position:start])
        position = start
        newline = "\r\n" if original[start].endswith("\r\n") else "\n"
        replacement: list[str] = []
        for edit in edits:
            if edit.startswith("+"):
                replacement.append(edit[1:] + newline)
            else:
                if edit.startswith(" "):
                    line = original[position]
                    replacement.append(line if line.endswith("\n") else line + newline)
                position += 1
        if position == len(original) and replacement and not source.endswith("\n"):
            replacement[-1] = replacement[-1].removesuffix(newline)
        output.extend(replacement)
    return "".join(output + original[position:])


async def unified_update(patch: str, read: Callable[[str], Awaitable[str]]) -> str:
    lines = patch.splitlines()
    if not lines or lines[0] != BEGIN_PATCH or lines[-1] != _END_PATCH:
        raise ValueError(_FORMAT)
    index = 1
    records: list[str] = []
    seen: set[str] = set()
    while index < len(lines) - 1:
        header = lines[index]
        if not header.startswith(_UPDATE_FILE_PREFIX):
            raise ValueError(_FORMAT)
        path = header.removeprefix(_UPDATE_FILE_PREFIX)
        if not path or path in seen or any(char in path for char in '\t"\\'):
            raise ValueError(_FORMAT)
        seen.add(path)
        start = index + 1
        index = start
        while index < len(lines) - 1 and not lines[index].startswith("*** "):
            index += 1
        original = await read(path)
        updated = _update(original, lines[start:index])
        for record in unified_diff(
            original.splitlines(True),
            updated.splitlines(True),
            "a/" + path + "\t",
            "b/" + path + "\t",
        ):
            records.append(
                record
                if record.endswith("\n")
                else record + "\n\\ No newline at end of file\n"
            )
    if not records:
        raise ValueError("Patch contains no changes. " + _FORMAT)
    return "".join(records)
