from agent_context import ContextBudget
from xi_config import ModelProfileSettings

_DEFAULT_CONTEXT_WINDOW = 32_768
_DEFAULT_OUTPUT_RESERVE = 4_096
_REQUEST_OVERHEAD = 4_096


def context_budget(profile: ModelProfileSettings) -> ContextBudget:
    window = profile.context_window or _DEFAULT_CONTEXT_WINDOW
    output = profile.max_tokens or min(_DEFAULT_OUTPUT_RESERVE, window // 4)
    overhead = min(_REQUEST_OVERHEAD, window // 4)
    return ContextBudget(window, output + overhead)
