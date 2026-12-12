from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AgentRequest:
    run_id: str
    conversation_id: str
    prompt: str
    instructions: str = ""
    context: str = ""
    summarize_tool_executions: bool = False
