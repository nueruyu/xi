from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError
from xi.composition import AppContainer, Settings


@pytest.mark.parametrize(
    ("model", "effort", "expected"),
    [
        (
            "openai:gpt-5.4",
            None,
            {"thinking_summary": True, "thinking": "low"},
        ),
        ("openai:gpt-6-luna", None, {"thinking_summary": True}),
        ("openai:gpt-6-luna", "high", {"thinking_summary": True, "thinking": "high"}),
        ("openai:gpt-5.4", "none", {"thinking_summary": True, "thinking": False}),
    ],
)
def test_coding_agent_reads_reasoning_effort_from_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    model: str,
    effort: str | None,
    expected: dict[str, object],
) -> None:
    monkeypatch.setenv("XI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("XI_MODEL", model)
    if effort is None:
        monkeypatch.delenv("XI_REASONING_EFFORT", raising=False)
    else:
        monkeypatch.setenv("XI_REASONING_EFFORT", effort)
    with patch("xi.composition._container.PydanticCodingAgent", autospec=True) as agent:
        _ = AppContainer(Settings.from_environment()).coding_agent
        assert agent.call_args.args[1] == model
        assert agent.call_args.kwargs["model_settings"] == expected


def test_invalid_reasoning_effort_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XI_REASONING_EFFORT", "higher")
    with pytest.raises(ValidationError):
        Settings.from_environment()
