from typing import cast

from pydantic_ai.settings import ModelSettings, ThinkingEffort

from .._config import AgentConfig


def model_settings(config: AgentConfig) -> ModelSettings:
    settings = ModelSettings(thinking_summary=True)
    if config.reasoning_effort is not None:
        settings["thinking"] = (
            False
            if config.reasoning_effort == "none"
            else cast(ThinkingEffort, config.reasoning_effort)
        )
    if config.temperature is not None:
        settings["temperature"] = config.temperature
    if config.max_tokens is not None:
        settings["max_tokens"] = config.max_tokens
    return settings
