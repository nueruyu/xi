from pydantic_ai.models.openai import OpenAIResponsesModelSettings

DEFAULT_CODING_MODEL = "openai:gpt-5.4"
DEFAULT_CODING_MODEL_SETTINGS = OpenAIResponsesModelSettings(
    openai_reasoning_effort="low", openai_reasoning_summary="auto"
)
