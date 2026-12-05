from pydantic_ai.settings import ModelSettings, ThinkingEffort
from xi_config import DEFAULT_CODING_MODEL as DEFAULT_CODING_MODEL
from xi_config import ReasoningEffort as ReasoningEffort

_DEFAULT_CODING_REASONING_EFFORT: ThinkingEffort = "low"


def coding_model_settings(
    model: str,
    reasoning_effort: ReasoningEffort | None,
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
) -> ModelSettings:
    if reasoning_effort is None and model == DEFAULT_CODING_MODEL:
        reasoning_effort = _DEFAULT_CODING_REASONING_EFFORT
    settings = ModelSettings(thinking_summary=True)
    if reasoning_effort is not None:
        settings["thinking"] = False if reasoning_effort == "none" else reasoning_effort
    if temperature is not None:
        settings["temperature"] = temperature
    if max_tokens is not None:
        settings["max_tokens"] = max_tokens
    return settings
