from pathlib import Path
from unittest.mock import patch

import pytest
from agent import AgentConfig
from xi.composition import AppContainer, Settings
from xi_config import ModelProfile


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
        assert config.reasoning_effort == (
            "none" if reasoning is False else reasoning
        )


def test_invalid_reasoning_effort_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("XI_CONFIG_FILE", raising=False)
    monkeypatch.setenv("XI_REASONING_EFFORT", "higher")
    with pytest.raises(ValueError, match="reasoning_effort"):
        Settings.from_environment()


def test_configured_medium_profile_is_used_by_the_agent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "xi.toml"
    config.write_text(
        """
[models.low]
model = "openai:small"
reasoning_effort = "none"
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
    assert settings.model_profiles.resolve(ModelProfile.LOW).model == "openai:small"
    assert (
        settings.model_profiles.resolve(ModelProfile.HIGH).model
        == "openrouter:provider/large"
    )
    with patch("xi.composition._container.Agent", autospec=True) as agent:
        _ = AppContainer(settings).coding_agent
        assert agent.call_args.args[0] == AgentConfig(
            "openai:standard", "medium", 0.4, 2048
        )


def test_explicit_config_path_is_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "missing.toml"
    monkeypatch.setenv("XI_CONFIG_FILE", str(path))
    with pytest.raises(ValueError, match="missing.toml"):
        Settings.from_environment()


def test_run_summary_uses_low_profile(tmp_path: Path) -> None:
    with patch(
        "xi.composition._container.PydanticRunSummarizer", autospec=True
    ) as inference:
        settings = Settings(tmp_path)
        _ = AppContainer(settings).run_summarizer
        profile = settings.model_profiles.resolve(ModelProfile.LOW)
        assert inference.call_args.args[0] == profile.model
