from agent_context import Summary
from pydantic_ai import Agent
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings


class PydanticSummaryInference:
    def __init__(self, model: str | Model, model_settings: ModelSettings) -> None:
        self._agent = Agent(
            model,
            output_type=Summary,
            model_settings=model_settings,
            name="xi_run_summary",
            defer_model_check=True,
        )

    async def infer(self, content: str, instructions: str) -> Summary:
        result = await self._agent.run(content, instructions=instructions)
        return result.output
