from collections.abc import AsyncIterable

from ._context_budget import ContextBudget


async def read_excerpt(
    records: AsyncIterable[str],
    budget: ContextBudget,
    *,
    max_tokens: int,
    prefix: str = "",
    truncated_suffix: str = "",
) -> str | None:
    """Read a bounded prefix of records without splitting individual records."""
    limit = min(max_tokens, budget.available_tokens)
    if budget.estimate(prefix + truncated_suffix) > limit:
        return None
    parts = [prefix] if prefix else []
    count = 0
    async for record in records:
        candidate = "\n".join([*parts, record])
        if budget.estimate(candidate + truncated_suffix) > limit:
            return "\n".join(parts) + truncated_suffix if count else None
        parts.append(record)
        count += 1
    return "\n".join(parts)
