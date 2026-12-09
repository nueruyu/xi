from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class ModelUsage:
    """Cumulative measured model consumption, independent of agent behavior."""

    requests: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    reasoning_tokens: int
    cost_usd: Decimal | None
    unmeasured_requests: int = 0
    cost_incomplete: bool = False
    usage_incomplete: bool = False
