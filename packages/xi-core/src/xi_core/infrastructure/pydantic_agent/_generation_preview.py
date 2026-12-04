import asyncio
import json
from collections.abc import Callable

from pydantic import TypeAdapter, ValidationError
from pydantic_ai.messages import TextPart, ThinkingPart, ToolCallPart
from pydantic_ai.result import AgentStream

from ...application.run import GenerationPreview

_PREVIEW_CHARACTERS = 4096
_PREVIEW_INTERVAL_SECONDS = 0.05
_arguments = TypeAdapter(dict[str, object])


def _tail(text: str) -> str:
    if len(text) > _PREVIEW_CHARACTERS:
        return "…" + text[-_PREVIEW_CHARACTERS:]
    return text


def _argument_preview(part: ToolCallPart) -> str:
    if not part.args:
        return ""
    if isinstance(part.args, str):
        try:
            fields = _arguments.validate_json(
                part.args, experimental_allow_partial="trailing-strings"
            )
        except ValidationError:
            return _tail(part.args)
    else:
        fields = part.args
    return _tail(
        "\n".join(
            f"{key}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}"
            for key, value in fields.items()
        )
    )


def _generation_preview(
    stream: AgentStream[object, object], index: int
) -> GenerationPreview | None:
    parts = stream.response.parts
    if index >= len(parts):
        return None
    part = parts[index]
    if isinstance(part, TextPart) and part.content:
        return GenerationPreview(stream.run_id, _tail(part.content))
    if isinstance(part, ThinkingPart) and part.content:
        return GenerationPreview(stream.run_id, _tail(part.content), kind="reasoning")
    if isinstance(part, ToolCallPart):
        return GenerationPreview(
            stream.run_id, _argument_preview(part), part.tool_name, kind="tool"
        )
    return None


class StreamingResponsePreview:
    def __init__(
        self,
        stream: AgentStream[object, object],
        publish: Callable[[GenerationPreview | None], None],
    ) -> None:
        self._stream = stream
        self._publish = publish
        self._loop = asyncio.get_running_loop()
        self._index: int | None = None
        self._pending: asyncio.TimerHandle | None = None
        self._next_update_at = 0.0

    def update(self, index: int) -> None:
        self._index = index
        if self._pending is not None:
            return
        if self._loop.time() >= self._next_update_at:
            self._emit()
        else:
            self._pending = self._loop.call_at(self._next_update_at, self._emit)

    def finish(self, index: int) -> None:
        if self._index == index:
            self.clear()

    def clear(self) -> None:
        if self._pending is not None:
            self._pending.cancel()
            self._pending = None
        if self._index is not None:
            self._index = None
            self._publish(None)

    def _emit(self) -> None:
        self._pending = None
        if self._index is not None:
            self._publish(_generation_preview(self._stream, self._index))
            self._next_update_at = self._loop.time() + _PREVIEW_INTERVAL_SECONDS
