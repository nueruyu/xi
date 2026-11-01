from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from hashlib import sha256
from typing import Any, cast

import pytest
from xi_core.skills.concept_selection import ConceptSelectionSkill
from xi_core.skills.operation_elaboration import OperationElaborationSkill

from evals.concept_modeling import run as runner
from evals.concept_modeling.case import OPERATIONS_PROBLEM, PROBLEM
from evals.concept_modeling.contracts import (
    ConceptSelection,
    ModelingAnswer,
    Operation,
    ModelingProblem,
    OperationAnalysis,
    UseCaseOperations,
)

_CASE_NAMES = (
    "Open a response",
    "Associate a later report",
    "Assign an investigator",
    "Begin investigation",
    "Record restoration",
    "Complete the response",
)


@pytest.mark.asyncio
async def test_three_conditions_use_independent_sessions_and_report_operations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[str] = []
    events: list[str] = []
    original = PROBLEM.description

    class FakeScope:
        def __init__(self, model: str, max_steps: int) -> None:
            assert model == "test-model"
            assert max_steps == 6

        @asynccontextmanager
        async def session(self, session_id: str) -> AsyncGenerator[None]:
            sessions.append(session_id)
            yield

    selections = [
        ConceptSelection(
            name="alert",
            kind="entity_snapshot",
            reason="Read the anomaly report's contents.",
        ),
        ConceptSelection(
            name="incident_case",
            kind="managed_entity",
            reason="Manage the response work.",
        ),
        ConceptSelection(
            name="assignee",
            kind="entity_reference",
            reason="Identify the investigator.",
        ),
        ConceptSelection(
            name="response_status",
            kind="value",
            reason="Track progress.",
        ),
        ConceptSelection(
            name="restoration_time",
            kind="value",
            reason="Record the restoration timestamp.",
        ),
        ConceptSelection(
            name="restoration_description",
            kind="value",
            reason="Record what was restored.",
        ),
    ]

    class FakeService:
        async def elaborate(
            self, problem: ModelingProblem, skill: OperationElaborationSkill
        ) -> OperationAnalysis:
            assert problem.description == OPERATIONS_PROBLEM.description
            assert "### Candidate meanings" not in problem.description
            assert isinstance(skill, OperationElaborationSkill)
            assert "Identify required information" in skill.guidance
            assert "Do not introduce additional requirements" in skill.guidance
            events.append("elaborate")
            return OperationAnalysis(
                use_cases=[
                    UseCaseOperations(
                        name=name,
                        operations=[
                            Operation(
                                description=f"Perform the processing for {name}.",
                                reads=[
                                    "Affected system from the monitoring report",
                                    "Observed condition from the monitoring report",
                                ],
                                changes=["Association of report with response"],
                            )
                        ],
                    )
                    for name in _CASE_NAMES
                ]
            )

        async def model(
            self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
        ) -> ModelingAnswer:
            if skill is None:
                assert problem.description == original
                events.append("baseline")
                return ModelingAnswer(concepts=[])
            if "## Model-generated use-case operations" in problem.description:
                assert "### Candidate meanings" in problem.description
                assert '"name": "Open a response"' in problem.description
                assert '"reads": [' in problem.description
                assert '"changes": [' in problem.description
                assert "Affected system from the monitoring report" in (
                    problem.description
                )
                events.append("two_stage")
                return ModelingAnswer(concepts=selections)
            assert problem.description == original
            events.append("skill_v3")
            return ModelingAnswer(concepts=selections[:1])

    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "ConceptModelingService", FakeService)

    report = await runner.evaluate(model="test-model", repeats=2)

    assert events == [
        "baseline",
        "baseline",
        "skill_v3",
        "skill_v3",
        "elaborate",
        "two_stage",
        "elaborate",
        "two_stage",
    ]
    assert len(sessions) == len(set(sessions)) == 8
    assert PROBLEM.description == original
    assert report["task_sha256"] == sha256(original.encode("utf-8")).hexdigest()
    assert report["operation_skill_version"] == "v1"
    assert report["operation_skill_sha256"] == sha256(
        runner.read_operation_skill().guidance.encode("utf-8")
    ).hexdigest()
    assert (
        report["operation_task_sha256"]
        == sha256(OPERATIONS_PROBLEM.description.encode("utf-8")).hexdigest()
    )

    runs = cast(list[dict[str, Any]], report["runs"])
    assert [run["condition"] for run in runs] == (
        ["baseline", "baseline"]
        + ["skill_v3", "skill_v3"]
        + ["skill_v3_two_stage", "skill_v3_two_stage"]
    )
    assert all(
        "operation_analysis" not in run and "augmented_task_sha256" not in run
        for run in runs[:4]
    )
    assert all(
        len(run["operation_analysis"]["use_cases"]) == len(_CASE_NAMES)
        for run in runs[4:]
    )
    assert runs[4]["operation_analysis"]["use_cases"][0]["operations"][0][
        "reads"
    ] == [
        "Affected system from the monitoring report",
        "Observed condition from the monitoring report",
    ]
    assert runs[4]["operation_analysis"]["use_cases"][0]["operations"][0][
        "changes"
    ] == ["Association of report with response"]
    assert all(len(run["augmented_task_sha256"]) == 64 for run in runs[4:])
    assert runs[4]["answer"]["concepts"][0]["reason"] == (
        "Read the anomaly report's contents."
    )
    assert runs[4]["grade"]["exact"]

    summary = cast(dict[str, Any], report["summary"])
    assert summary["baseline"]["joint_f1"] == 0.0
    assert summary["skill_v3"]["joint_f1"] < 1.0
    assert summary["skill_v3_two_stage"]["joint_f1"] == 1.0
    assert summary["delta_joint_f1"] > 0
    assert summary["delta_two_stage_vs_skill_v3_joint_f1"] > 0
    assert summary["delta_two_stage_vs_baseline_joint_f1"] == 1.0


@pytest.mark.asyncio
async def test_zero_repeats_is_rejected() -> None:
    with pytest.raises(ValueError, match="repeats must be at least 1"):
        await runner.evaluate(model="test-model", repeats=0)
