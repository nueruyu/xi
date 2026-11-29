import json
from typing import cast

from pydantic_ai.messages import ToolReturn


def tool_detail(value: object) -> str:
    def excerpt(text: str, limit: int) -> str:
        if len(text) <= limit:
            return text
        return text[: limit - 4096] + "\n[Output truncated]\n" + text[-4096:]

    if isinstance(value, ToolReturn):
        value = cast(ToolReturn[object], value).return_value
    if isinstance(value, str):
        return excerpt(value, 120_000)
    if (
        isinstance(value, dict)
        and {"stdout", "stderr"} <= value.keys()
        and "exit_code" in value
    ):
        streams = cast(dict[str, object], value)
        return json.dumps(
            {
                "exit_code": streams["exit_code"],
                "stdout": excerpt(str(streams["stdout"]), 58_000),
                "stderr": excerpt(str(streams["stderr"]), 58_000),
            },
            ensure_ascii=False,
        )
    return excerpt(json.dumps(value, ensure_ascii=False, default=str), 120_000)
