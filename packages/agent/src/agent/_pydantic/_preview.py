import asyncio
import json
import logging
from collections.abc import Callable

from pydantic import TypeAdapter, ValidationError
from pydantic_ai.messages import TextPart, ThinkingPart, ToolCallPart
from pydantic_ai.result import AgentStream

from .._observer import GenerationPreview

_PREVIEW_CHARACTERS = 4096
_PREVIEW_INTERVAL_SECONDS = 0.05
_arguments = TypeAdapter(dict[str, object])
_log = logging.getLogger(__name__)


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
    stream: AgentStream[object, object],
    index: int,
    output_id: str | None = None,
    first_index: int | None = None,
) -> GenerationPreview | None:
    parts = stream.response.parts
    if index >= len(parts):
        return None
    part = parts[index]
    if isinstance(part, TextPart):
        start = first_index if first_index is not None else index
        text = "".join(
            item.content
            for item in parts[start : index + 1]
            if isinstance(item, TextPart)
        )
        if text.strip():
            return GenerationPreview(
                stream.run_id, _tail(text), output_id=output_id
            )
    if isinstance(part, ThinkingPart) and part.content:
        return GenerationPreview(stream.run_id, _tail(part.content), kind="reasoning")
    if isinstance(part, ToolCallPart):
        return GenerationPreview(
            stream.run_id, _argument_preview(part), part.tool_name, kind="tool"
        )
    return None


class GenerationPreviewPublisher:
    def __init__(
        self,
        stream: AgentStream[object, object],
        publish: Callable[[GenerationPreview | None], None],
    ) -> None:
        self._stream = stream
        self._publish = publish
        self._loop = asyncio.get_running_loop()
        self._index: int | None = None
        self._output_id: str | None = None
        self._first_index: int | None = None
        self._pending: asyncio.TimerHandle | None = None
        self._next_update_at = 0.0

    def update(
        self, index: int, output_id: str | None = None, first_index: int | None = None
    ) -> None:
        self._index = index
        self._output_id = output_id
        self._first_index = first_index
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
            try:
                self._publish(None)
            except Exception:
                _log.exception("Could not clear generation preview")

    def _emit(self) -> None:
        self._pending = None
        if self._index is not None:
            try:
                self._publish(
                    _generation_preview(
                        self._stream, self._index, self._output_id, self._first_index
                    )
                )
            except Exception:
                _log.exception("Could not publish generation preview")
            self._next_update_at = self._loop.time() + _PREVIEW_INTERVAL_SECONDS
