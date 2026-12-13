from pathlib import Path
from unittest.mock import create_autospec, patch

import pytest
from agent import Agent, AgentConfig
from xi.application.run import CodingAgentRequest
from xi.composition import AppContainer, Settings
from xi.domain.run import ModelProfile, RunId
from xi.domain.session import SessionId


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


async def test_configured_profiles_are_used_by_coding_and_summary_agents(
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
    expected = {
        ModelProfile.LOW: AgentConfig("openai:small", "none", 0.1, 512),
        ModelProfile.MEDIUM: AgentConfig("openai:standard", "medium", 0.4, 2048),
        ModelProfile.HIGH: AgentConfig("openrouter:provider/large", "high"),
    }
    agents = {
        config: create_autospec(Agent, instance=True) for config in expected.values()
    }
    with patch(
        "xi.composition._container.Agent", autospec=True, side_effect=agents.__getitem__
    ) as agent:
        container = AppContainer(settings)
        coding = container.coding_agent
        assert agent.call_count == len(expected)

        for profile, config in expected.items():
            request = CodingAgentRequest(
                RunId(profile.value),
                SessionId("session"),
                f"Select {profile.value}",
                ("owner/repo",),
                model_profile=profile,
            )
            await coding.run(request)
            runtime = agents[config]
            runtime.run.assert_awaited_once()
            agent_request = runtime.run.await_args.args[0]
            assert agent_request.prompt == request.instruction
            assert "# Role and task execution" in agent_request.instructions
            assert "# Completion and verification" in agent_request.instructions
            assert "make the actual changes" in agent_request.instructions
            assert "Session repositories: owner/repo." in agent_request.instructions
            assert "xic list" in agent_request.instructions
            assert "xic web-search" in agent_request.instructions
            assert "xic web-fetch" in agent_request.instructions
            assert "standard git and gh" in agent_request.instructions
            assert "may require approval" in agent_request.instructions
            assert agent_request.summarize_tool_executions

        _ = container.run_summarizer
        agent.assert_called_with(expected[ModelProfile.LOW])


def test_explicit_config_path_is_required(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "missing.toml"
    monkeypatch.setenv("XI_CONFIG_FILE", str(path))
    with pytest.raises(ValueError, match="missing.toml"):
        Settings.from_environment()
