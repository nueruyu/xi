import json
from bisect import bisect_right
from typing import cast

from pydantic_ai.messages import ToolReturn

_DETAIL_LIMIT = 120_000
_STREAM_LIMIT = 58_000
_TAIL_LENGTH = 4096
_TRUNCATED = "\n[Output truncated]\n"
_OUTPUT_FIELDS = (
    "execution_id",
    "execution_status",
    "error",
    "stdout_bytes",
    "stderr_bytes",
    "stdout_saved_bytes",
    "stderr_saved_bytes",
    "output_status",
    "output_error",
)


def _excerpt(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head_length = limit - _TAIL_LENGTH - len(_TRUNCATED)
    return text[:head_length] + _TRUNCATED + text[-_TAIL_LENGTH:]


def _process_stream(text: str) -> str:
    sample = _excerpt(text, _STREAM_LIMIT)
    if len(json.dumps(sample, ensure_ascii=False)) <= _STREAM_LIMIT:
        return sample
    # Escaped characters consume additional space in the stored process JSON.
    tail = _TRUNCATED + text[-_TAIL_LENGTH:]
    head_lengths = range(min(_STREAM_LIMIT, len(text) - _TAIL_LENGTH) + 1)
    stop = bisect_right(
        head_lengths,
        _STREAM_LIMIT,
        key=lambda n: len(json.dumps(text[:n] + tail, ensure_ascii=False)),
    )
    return text[: stop - 1] + tail


def tool_detail(value: object) -> str:
    if isinstance(value, ToolReturn):
        value = cast(ToolReturn[object], value).return_value
    if isinstance(value, str):
        return _excerpt(value, _DETAIL_LIMIT)
    if (
        isinstance(value, dict)
        and {"stdout", "stderr"} <= value.keys()
        and "exit_code" in value
    ):
        streams = cast(dict[str, object], value)
        return json.dumps(
            {
                "exit_code": streams["exit_code"],
                "stdout": _process_stream(str(streams["stdout"])),
                "stderr": _process_stream(str(streams["stderr"])),
                **{key: streams[key] for key in _OUTPUT_FIELDS if key in streams},
            },
            ensure_ascii=False,
        )
    return _excerpt(json.dumps(value, ensure_ascii=False, default=str), _DETAIL_LIMIT)
