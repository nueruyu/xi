from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from hashlib import sha256
from typing import Any, cast

import pytest
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling import run as runner
from evals.concept_modeling.case import (
    CRITERIA_TEXT,
    CRITERION_IDS,
    JUDGE_TEMPLATE,
    PROBLEM,
)
from evals.concept_modeling.contracts import (
    AnalysisAnswer,
    CriterionJudgment,
    EvaluationResult,
    JudgingProblem,
    ModelingProblem,
)


@pytest.mark.asyncio
async def test_free_text_comparison_and_private_llm_judging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[str] = []
    generator_calls: list[str] = []
    judge_calls: list[str] = []
    scope_settings: list[tuple[str, str | None]] = []

    class FakeClient:
        def __init__(self, model: str, reasoning_effort: str) -> None:
            self.model = model
            self.reasoning_effort = reasoning_effort

    class FakeScope:
        def __init__(
            self,
            model: str | None = None,
            llm_client: FakeClient | None = None,
            max_steps: int = 6,
        ) -> None:
            assert max_steps == 6
            if llm_client:
                scope_settings.append((llm_client.model, llm_client.reasoning_effort))
            else:
                assert model is not None
                scope_settings.append((model, None))

        @asynccontextmanager
        async def session(self, session_id: str) -> AsyncGenerator[None]:
            sessions.append(session_id)
            yield

    class FakeGenerator:
        async def model(
            self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
        ) -> AnalysisAnswer:
            assert problem.description == PROBLEM.description
            assert CRITERIA_TEXT not in problem.description
            assert "P01" not in problem.description
            if skill is None:
                generator_calls.append("baseline")
                return AnalysisAnswer(result="BASELINE answer")
            assert isinstance(skill, ConceptSelectionSkill)
            assert skill.guidance == runner.read_skill().guidance
            generator_calls.append("skill_v6")
            return AnalysisAnswer(result="SKILL answer")

    class FakeJudge:
        async def judge(self, problem: JudgingProblem) -> EvaluationResult:
            assert PROBLEM.description in problem.description
            assert CRITERIA_TEXT in problem.description
            assert JUDGE_TEMPLATE != problem.description
            is_skill = "SKILL answer" in problem.description
            assert is_skill or "BASELINE answer" in problem.description
            judge_calls.append("skill_v6" if is_skill else "baseline")
            supported = {"P01", "P02"} if is_skill else {"P01"}
            excerpt = "SKILL" if is_skill else "BASELINE"
            return EvaluationResult(
                judgments=[
                    CriterionJudgment(
                        criterion_id=identifier,
                        verdict="satisfied" if identifier in supported else "missing",
                        evidence=excerpt if identifier in supported else None,
                        reason="The answer explicitly supports this"
                        if (identifier in supported)
                        else "No evidence in the answer.",
                    )
                    for identifier in CRITERION_IDS
                ]
            )

    monkeypatch.setattr(runner, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "ConceptModelingService", FakeGenerator)
    monkeypatch.setattr(runner, "ConceptEvaluationService", FakeJudge)

    report = await runner.evaluate(
        model="test-model", repeats=5, judge_model="test-judge"
    )

    assert generator_calls == ["baseline"] * 5 + ["skill_v6"] * 5
    assert judge_calls == generator_calls
    assert len(sessions) == len(set(sessions)) == 20
    assert sum(name.startswith("xi-concept-gen-") for name in sessions) == 10
    assert sum(name.startswith("xi-concept-judge-") for name in sessions) == 10
    assert scope_settings == [
        entry
        for _ in range(10)
        for entry in [("test-model", None), ("test-judge", "medium")]
    ]

    assert report["case_id"] == "theater_props_fragmented_requirements_v1"
    assert report["model"] == "test-model"
    assert report["judge_model"] == "test-judge"
    assert report["judge_reasoning_effort"] == "medium"
    assert report["model_reasoning_effort"] is None
    assert report["repeats_per_condition"] == 5
    assert report["skill_version"] == "v6"
    assert report["criterion_ids"] == list(CRITERION_IDS)
    assert report["task_sha256"] == sha256(PROBLEM.description.encode()).hexdigest()
    assert report["criteria_sha256"] == sha256(CRITERIA_TEXT.encode()).hexdigest()
    assert report["judge_prompt_sha256"] == sha256(JUDGE_TEMPLATE.encode()).hexdigest()
    assert (
        report["skill_sha256"]
        == sha256(runner.read_skill().guidance.encode()).hexdigest()
    )

    runs = cast(list[dict[str, Any]], report["runs"])
    assert len(runs) == 10
    assert [r["condition"] for r in runs] == ["baseline"] * 5 + ["skill_v6"] * 5
    assert [r["iteration"] for r in runs] == list(range(1, 6)) * 2
    assert runs[0]["answer"] == "BASELINE answer"
    assert runs[5]["answer"] == "SKILL answer"
    assert runs[5]["judgments"][0]["criterion_id"] == "P01"
    assert len(runs[5]["judgments"]) == 12
    assert runs[0]["grade"]["score"] == 0.0833
    assert runs[5]["grade"]["score"] == 0.1667
    assert "grade" in runs[0]

    summary = cast(dict[str, Any], report["summary"])
    assert summary["baseline"]["mean_score"] == 0.0833
    assert summary["skill_v6"]["mean_score"] == 0.1667
    assert summary["baseline"]["uncertain_judgments"] == 0
    assert summary["skill_v6"]["uncertain_judgments"] == 0
    assert summary["delta_score"] == 0.0834


@pytest.mark.asyncio
async def test_luna_reasoning_is_disabled_only_for_generation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured: list[tuple[str, str]] = []

    class FakeClient:
        def __init__(self, model: str, reasoning_effort: str) -> None:
            self.model = model
            self.reasoning_effort = reasoning_effort

    class FakeScope:
        def __init__(self, llm_client: FakeClient, max_steps: int) -> None:
            assert max_steps == 6
            configured.append((llm_client.model, llm_client.reasoning_effort))

        @asynccontextmanager
        async def session(self, session_id: str) -> AsyncGenerator[None]:
            yield

    class FakeGenerator:
        async def model(
            self, problem: ModelingProblem, skill: ConceptSelectionSkill | None
        ) -> AnalysisAnswer:
            return AnalysisAnswer(result="自由記述")

    class FakeJudge:
        async def judge(self, problem: JudgingProblem) -> EvaluationResult:
            return EvaluationResult(
                judgments=[
                    CriterionJudgment(
                        criterion_id=identifier,
                        verdict="missing",
                        evidence=None,
                        reason="No evidence.",
                    )
                    for identifier in CRITERION_IDS
                ]
            )

    monkeypatch.setattr(runner, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "ConceptModelingService", FakeGenerator)
    monkeypatch.setattr(runner, "ConceptEvaluationService", FakeJudge)

    report = await runner.evaluate(model="gpt-6-luna", repeats=1)

    assert (
        configured
        == [
            ("gpt-6-luna", "none"),
            ("gpt-5.4-mini", "medium"),
        ]
        * 2
    )
    assert report["model_reasoning_effort"] == "none"
    summary = cast(dict[str, Any], report["summary"])
    assert summary["delta_score"] == 0.0


@pytest.mark.asyncio
async def test_zero_repeats_is_rejected() -> None:
    with pytest.raises(ValueError, match="repeats must be at least 1"):
        await runner.evaluate(model="test-model", repeats=0)
