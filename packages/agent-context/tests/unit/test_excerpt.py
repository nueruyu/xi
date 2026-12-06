from collections.abc import AsyncIterator

from agent_context import ContextBudget, read_excerpt


async def test_excerpt_does_not_read_beyond_budget() -> None:
    seen: list[int] = []

    async def records() -> AsyncIterator[str]:
        for i in range(100):
            seen.append(i)
            yield "record " + str(i)

    result = await read_excerpt(
        records(),
        ContextBudget(100, estimator=len),
        max_tokens=27,
        prefix="Start",
        truncated_suffix="\nMore",
    )
    assert result == "Start\nrecord 0\nrecord 1\nMore"
    assert seen == [0, 1, 2]
