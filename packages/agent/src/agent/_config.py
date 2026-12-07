from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AgentConfig:
    model: str
    reasoning_effort: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
