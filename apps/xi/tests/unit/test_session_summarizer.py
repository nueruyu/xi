import json
from typing import cast
from unittest.mock import create_autospec, patch

from agent import Agent, AgentRequest
from agent_context import ContextBudget, ContextEntry
from pydantic import BaseModel
from xi.application.run import RunObservationService
from xi.domain.run import RunId
from xi.domain.session import SessionId, SessionSummary, SessionSummaryCheckpoint
from xi.infrastructure.agent_context import SessionHistorySummarizer
from xi.infrastructure.sqlite import SqliteDatabase, SqliteRunHistory


async def test_session_summary_respects_budget_and_preserves_generated_content() -> (
    None
):
    budget = ContextBudget(5000, estimator=lambda text: len(text.encode("utf-8")))
    agent = create_autospec(Agent, instance=True)
    generated_content = "\U0001f680" * 600

    async def generate(
        request: AgentRequest, *, output_type: type[BaseModel], **kwargs: object
    ) -> BaseModel:
        assert "600 characters" in request.instructions
        assert set(output_type.model_fields) == {"content"}
        return output_type.model_validate({"content": generated_content})

    agent.run.side_effect = generate
    summarizer = SessionHistorySummarizer(
        agent,
        create_autospec(RunObservationService, instance=True),
        create_autospec(SqliteDatabase, instance=True),
        create_autospec(SqliteRunHistory, instance=True),
        budget,
    )
    previous = SessionSummaryCheckpoint(
        RunId("previous"), SessionSummary("Work", "Done")
    )

    async def load(
        reference: str, representation: str, *, max_tokens: int
    ) -> str | None:
        content = reference + ("x" * 3000 if representation == "summary" else "")
        return content if budget.estimate(content) <= max_tokens else None

    with patch(
        "xi.infrastructure.agent_context._session_summarizer.SqliteContextSource",
        autospec=True,
    ) as source:
        source.return_value.list_entries.return_value = (
            ContextEntry("older", ("summary", "title")),
            ContextEntry("latest", ("summary", "title"), priority=1, required=True),
        )
        source.return_value.load.side_effect = load
        result = await summarizer.summarize(
            SessionId("session"), previous, RunId("latest")
        )

    assert result == generated_content
    assert len(result) == 600
    request = agent.run.await_args.args[0]
    assert isinstance(request, AgentRequest)
    assert budget.allows(request.prompt + request.instructions)
    payload = cast(dict[str, object], json.loads(request.prompt))
    assert payload["previous_summary"] == {"title": "Work", "content": "Done"}
    context = cast(dict[str, object], payload["run_context"])
    entries = cast(list[dict[str, object]], context["entries"])
    assert [(entry["reference"], entry["level"]) for entry in entries] == [
        ("older", 1),
        ("latest", 0),
    ]
