import json

from pydantic import TypeAdapter, ValidationError
from pydantic_ai.messages import TextPart, ThinkingPart, ToolCallPart
from pydantic_ai.result import AgentStream

from ...application.run import GenerationPreview

_PREVIEW_CHARACTERS = 4096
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


class StreamingResponsePreview:
    def __init__(self, stream: AgentStream[object, object]) -> None:
        self.stream = stream
        self.index: int | None = None

    def read(self) -> GenerationPreview | None:
        if self.index is None:
            return None
        parts = self.stream.response.parts
        if self.index >= len(parts):
            return None
        part = parts[self.index]
        if isinstance(part, TextPart) and part.content:
            return GenerationPreview(self.stream.run_id, _tail(part.content))
        if isinstance(part, ThinkingPart) and part.content:
            return GenerationPreview(
                self.stream.run_id, _tail(part.content), kind="reasoning"
            )
        if isinstance(part, ToolCallPart):
            return GenerationPreview(
                self.stream.run_id,
                _argument_preview(part),
                part.tool_name,
                kind="tool",
            )
        return None
