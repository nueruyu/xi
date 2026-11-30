import json

import pytest
from xi_core.infrastructure.pydantic_agent._tool_detail import tool_detail


@pytest.mark.parametrize("length", [119_999, 120_000, 120_001])
def test_detail_budget_includes_the_truncation_marker(length: int) -> None:
    text = "x" * (length - 3) + "end"
    result = tool_detail(text)
    assert len(result) == min(length, 120_000)
    assert result.endswith("end")
    assert ("[Output truncated]" in result) == (length > 120_000)


def test_process_detail_remains_bounded_json_after_escaping() -> None:
    stdout = "HEAD" + "\x00\r\n" * 40_000 + "TAIL"
    stderr = "START" + '"\\' * 60_000 + "END"
    detail = tool_detail({"exit_code": 2, "stdout": stdout, "stderr": stderr})
    assert len(detail) <= 120_000
    fields = json.loads(detail)
    assert fields["exit_code"] == 2
    assert fields["stdout"].startswith("HEAD") and fields["stdout"].endswith("TAIL")
    assert fields["stderr"].startswith("START") and fields["stderr"].endswith("END")
