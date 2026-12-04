from typing import Literal, TypeAlias

from pydantic_ai.settings import ModelSettings, ThinkingEffort

DEFAULT_CODING_MODEL = "openai:gpt-5.4"
_DEFAULT_CODING_REASONING_EFFORT: ThinkingEffort = "low"

ReasoningEffort: TypeAlias = ThinkingEffort | Literal["none"]


def coding_model_settings(
    model: str, reasoning_effort: ReasoningEffort | None
) -> ModelSettings:
    if reasoning_effort is None and model == DEFAULT_CODING_MODEL:
        reasoning_effort = _DEFAULT_CODING_REASONING_EFFORT
    settings = ModelSettings(thinking_summary=True)
    if reasoning_effort is not None:
        settings["thinking"] = False if reasoning_effort == "none" else reasoning_effort
    return settings
