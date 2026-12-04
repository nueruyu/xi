from pathlib import Path
from unittest.mock import patch

from xi_api._composition import AppContainer, Settings


def test_only_the_default_model_gets_the_xi_reasoning_preset(tmp_path: Path) -> None:
    with patch("xi_api._composition.PydanticCodingAgent", autospec=True) as agent:
        _ = AppContainer(Settings(tmp_path)).coding_agent
        assert agent.call_args.args[1] == "openai:gpt-5.4"
        assert agent.call_args.kwargs["model_settings"] == {
            "openai_reasoning_effort": "low",
            "openai_reasoning_summary": "auto",
        }

        _ = AppContainer(Settings(tmp_path, model="openai:gpt-5.5")).coding_agent
        assert agent.call_args.args[1] == "openai:gpt-5.5"
        assert agent.call_args.kwargs["model_settings"] is None
