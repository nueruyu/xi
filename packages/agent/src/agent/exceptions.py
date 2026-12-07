class ToolError(RuntimeError):
    """An expected operation failure to report to the model."""


class AgentObservationError(RuntimeError):
    """A tool lifecycle observation could not be recorded safely."""


class AgentCleanupError(RuntimeError):
    """Tool execution could not be settled safely before the agent ended."""
