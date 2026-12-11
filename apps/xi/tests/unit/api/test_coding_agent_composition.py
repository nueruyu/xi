from pathlib import Path
from unittest.mock import patch

import pytest
from agent import AgentConfig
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
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("XI_CONFIG_FILE", raising=False)
    monkeypatch.setenv("XI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("XI_MODEL", model)
    if effort is None:
        monkeypatch.delenv("XI_REASONING_EFFORT", raising=False)
    else:
        monkeypatch.setenv("XI_REASONING_EFFORT", effort)
    with patch("xi.composition._container.Agent", autospec=True) as agent:
        _ = AppContainer(Settings.from_environment()).coding_agent
        config = agent.call_args.args[0]
        assert isinstance(config, AgentConfig)
        assert config.model == model
        reasoning = expected.get("thinking")
        assert config.reasoning_effort == ("none" if reasoning is False else reasoning)


def test_invalid_reasoning_effort_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("XI_CONFIG_FILE", raising=False)
    monkeypatch.setenv("XI_REASONING_EFFORT", "higher")
    with pytest.raises(ValueError, match="reasoning_effort"):
        Settings.from_environment()


def test_configured_profiles_are_used_by_coding_and_summary_agents(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "xi.toml"
    config.write_text(
        """
[models.low]
model = "openai:small"
reasoning_effort = "none"
temperature = 0.1
max_tokens = 512
[models.medium]
model = "openai:standard"
reasoning_effort = "medium"
temperature = 0.4
max_tokens = 2048
[models.high]
model = "openrouter:provider/large"
reasoning_effort = "high"
""",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("XI_CONFIG_FILE", raising=False)
    monkeypatch.setenv("XI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("XI_MODEL", "ignored")
    monkeypatch.setenv("XI_REASONING_EFFORT", "ignored")
    settings = Settings.from_environment()
    with patch("xi.composition._container.Agent", autospec=True) as agent:
        container = AppContainer(settings)
        _ = container.coding_agent
        low = AgentConfig("openai:small", "none", 0.1, 512)
        assert agent.call_count == 3
        agent.assert_any_call(low)
        agent.assert_any_call(AgentConfig("openai:standard", "medium", 0.4, 2048))
        agent.assert_any_call(AgentConfig("openrouter:provider/large", "high"))

        _ = container.run_summarizer
        assert agent.call_count == 4
        agent.assert_called_with(low)


def test_explicit_config_path_is_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "missing.toml"
    monkeypatch.setenv("XI_CONFIG_FILE", str(path))
    with pytest.raises(ValueError, match="missing.toml"):
        Settings.from_environment()
