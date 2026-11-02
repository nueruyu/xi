from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from hashlib import sha256
from typing import Any, cast

import pytest
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling import run as runner
from evals.concept_modeling.case import PROBLEM
from evals.concept_modeling.contracts import (
    ConceptSelection,
    ModelingAnswer,
    ModelingProblem,
)


@pytest.mark.asyncio
async def test_single_stage_comparison_and_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[str] = []
    calls: list[str] = []
    original = PROBLEM.description

    class FakeScope:
        def __init__(self, model: str, max_steps: int) -> None:
            assert model == "test-model"
            assert max_steps == 6

        @asynccontextmanager
        async def session(self, session_id: str) -> AsyncGenerator[None]:
            sessions.append(session_id)
            yield

    expected = [
        ("alert", "entity_snapshot"),
        ("incident_case", "managed_entity"),
        ("assignee", "entity_reference"),
        ("response_status", "value"),
        ("restoration_time", "value"),
        ("restoration_description", "value"),
    ]

    class FakeService:
        async def model(
            self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
        ) -> ModelingAnswer:
            assert problem.description == original
            if skill is None:
                calls.append("baseline")
                return ModelingAnswer(concepts=[])
            assert isinstance(skill, ConceptSelectionSkill)
            assert skill.guidance == runner.read_skill().guidance
            calls.append("skill_v6")
            return ModelingAnswer(
                concepts=[
                    ConceptSelection.model_validate(
                        {
                            "name": name,
                            "kind": kind,
                            "reason": "The processing requires this distinct concept.",
                        }
                    )
                    for name, kind in expected
                ]
            )

    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "ConceptModelingService", FakeService)

    report = await runner.evaluate(model="test-model", repeats=5)

    assert calls == ["baseline"] * 5 + ["skill_v6"] * 5
    assert len(sessions) == len(set(sessions)) == 10
    assert PROBLEM.description == original
    assert report["skill_version"] == "v6"
    assert report["repeats_per_condition"] == 5
    assert report["reasoning_effort"] is None
    assert report["task_sha256"] == sha256(original.encode("utf-8")).hexdigest()
    assert (
        report["skill_sha256"]
        == sha256(runner.read_skill().guidance.encode("utf-8")).hexdigest()
    )
    assert "operation_task_sha256" not in report
    assert "operation_skill_sha256" not in report

    runs = cast(list[dict[str, Any]], report["runs"])
    assert [run["condition"] for run in runs] == ["baseline"] * 5 + ["skill_v6"] * 5
    assert [run["iteration"] for run in runs] == list(range(1, 6)) * 2
    assert all(
        "operation_analysis" not in run and "augmented_task_sha256" not in run
        for run in runs
    )
    assert runs[5]["answer"]["concepts"][0]["reason"] == (
        "The processing requires this distinct concept."
    )
    assert runs[5]["grade"]["exact"]

    summary = cast(dict[str, Any], report["summary"])
    assert set(summary) == {"baseline", "skill_v6", "delta_joint_f1"}
    assert summary["baseline"]["joint_f1"] == 0.0
    assert summary["skill_v6"]["joint_f1"] == 1.0
    assert summary["delta_joint_f1"] == 1.0


@pytest.mark.asyncio
async def test_luna_evaluation_disables_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured: list[tuple[str, str, int]] = []

    class FakeClient:
        def __init__(self, model: str, reasoning_effort: str) -> None:
            self.model = model
            self.reasoning_effort = reasoning_effort

    class FakeScope:
        def __init__(self, llm_client: FakeClient, max_steps: int) -> None:
            configured.append(
                (llm_client.model, llm_client.reasoning_effort, max_steps)
            )

        @asynccontextmanager
        async def session(self, session_id: str) -> AsyncGenerator[None]:
            yield

    class FakeService:
        async def model(
            self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
        ) -> ModelingAnswer:
            return ModelingAnswer(concepts=[])

    monkeypatch.setattr(runner, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "ConceptModelingService", FakeService)

    report = await runner.evaluate(model="gpt-6-luna", repeats=1)

    assert configured == [("gpt-6-luna", "none", 6)] * 2
    assert report["reasoning_effort"] == "none"
    assert report["repeats_per_condition"] == 1


@pytest.mark.asyncio
async def test_zero_repeats_is_rejected() -> None:
    with pytest.raises(ValueError, match="repeats must be at least 1"):
        await runner.evaluate(model="test-model", repeats=0)
