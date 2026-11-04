from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from hashlib import sha256

from litellm import get_llm_provider
from typing import Any, cast

import pytest
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling import run as runner
from evals.concept_modeling.case import CASES, JUDGE_TEMPLATE
from evals.concept_modeling.contracts import (
    AnalysisAnswer,
    CriterionJudgment,
    DesignProblem,
    EvaluationResult,
    JudgingProblem,
)


@pytest.mark.asyncio
async def test_six_case_comparison_with_private_llm_judging(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions: list[str] = []
    generator_calls: list[tuple[str, str]] = []
    judge_calls: list[tuple[str, str]] = []
    scope_settings: list[tuple[str, str | None]] = []
    cases_by_problem = {case.problem.description: case for case in CASES}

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
        async def review(
            self, problem: DesignProblem, skill: ConceptSelectionSkill | None
        ) -> AnalysisAnswer:
            case = cases_by_problem[problem.description]
            assert case.criteria_text not in problem.description
            assert all(id not in problem.description for id in case.criterion_ids)
            condition = "baseline" if skill is None else "skill_v6"
            if skill is not None:
                assert skill.guidance == runner.read_skill().guidance
            generator_calls.append((case.id, condition))
            return AnalysisAnswer(result=f"{case.id} {condition} answer")

    class FakeJudge:
        async def judge(self, problem: JudgingProblem) -> EvaluationResult:
            matches = [
                case
                for case in CASES
                if case.problem.description in problem.description
            ]
            assert len(matches) == 1
            case = matches[0]
            assert case.criteria_text in problem.description
            assert JUDGE_TEMPLATE != problem.description
            assert runner.read_skill().guidance not in problem.description
            condition = (
                "skill_v6"
                if f"{case.id} skill_v6 answer" in problem.description
                else "baseline"
            )
            assert f"{case.id} {condition} answer" in problem.description
            judge_calls.append((case.id, condition))
            supported = (
                set(case.criterion_ids[:2])
                if condition == "skill_v6"
                else {case.criterion_ids[0]}
            )
            return EvaluationResult(
                judgments=[
                    CriterionJudgment(
                        criterion_id=identifier,
                        verdict="satisfied" if identifier in supported else "missing",
                        evidence=case.id if identifier in supported else None,
                        reason="Explicitly supported"
                        if identifier in supported
                        else "Absent",
                    )
                    for identifier in case.criterion_ids
                ]
            )

    monkeypatch.setattr(runner, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "DesignReviewService", FakeGenerator)
    monkeypatch.setattr(runner, "DesignEvaluationService", FakeJudge)

    report = await runner.evaluate(
        model="test-model", repeats=2, judge_model="test-judge"
    )
    expected = [
        (case.id, condition)
        for case in CASES
        for _ in range(2)
        for condition in ("baseline", "skill_v6")
    ]
    assert generator_calls == judge_calls == expected
    assert len(sessions) == len(set(sessions)) == 48
    assert sum(name.startswith("xi-design-gen-") for name in sessions) == 24
    assert sum(name.startswith("xi-design-judge-") for name in sessions) == 24
    assert scope_settings == [
        entry
        for _ in range(24)
        for entry in [("test-model", None), ("test-judge", "medium")]
    ]

    assert report["suite_id"] == "design_boundary_review_v1"
    assert report["model"] == "test-model"
    assert report["judge_model"] == "test-judge"
    assert report["judge_reasoning_effort"] == "medium"
    assert report["model_reasoning_effort"] is None
    assert report["repeats_per_condition_per_case"] == 2
    assert report["skill_version"] == "v6"
    assert report["judge_prompt_sha256"] == sha256(JUDGE_TEMPLATE.encode()).hexdigest()
    assert (
        report["skill_sha256"]
        == sha256(runner.read_skill().guidance.encode()).hexdigest()
    )

    case_meta = cast(list[dict[str, Any]], report["cases"])
    assert [item["id"] for item in case_meta] == [case.id for case in CASES]
    for entry, case in zip(case_meta, CASES, strict=True):
        assert entry["kind"] == case.kind
        assert entry["criterion_ids"] == list(case.criterion_ids)
        assert (
            entry["problem_sha256"]
            == sha256(case.problem.description.encode()).hexdigest()
        )
        assert (
            entry["criteria_sha256"] == sha256(case.criteria_text.encode()).hexdigest()
        )

    runs = cast(list[dict[str, Any]], report["runs"])
    assert len(runs) == 24
    assert [(run["case_id"], run["condition"]) for run in runs] == expected
    assert [run["iteration"] for run in runs] == [1, 1, 2, 2] * 6
    assert runs[0]["answer"] == f"{CASES[0].id} baseline answer"
    assert runs[1]["answer"] == f"{CASES[0].id} skill_v6 answer"
    assert runs[1]["judgments"][0]["criterion_id"] == CASES[0].criterion_ids[0]
    assert len(runs[1]["judgments"]) == 4
    assert runs[0]["grade"]["score"] == 0.25
    assert runs[1]["grade"]["score"] == 0.5
    assert "judge_input_sha256" in runs[0]

    summary = cast(dict[str, Any], report["summary"])
    assert summary["baseline"]["mean_score"] == 0.25
    assert summary["skill_v6"]["mean_score"] == 0.5
    assert summary["baseline"]["run_count"] == 12
    assert summary["skill_v6"]["run_count"] == 12
    assert summary["delta_score"] == 0.25
    for case in CASES:
        by_case = summary["by_case"][case.id]
        assert by_case["baseline"]["run_count"] == 2
        assert by_case["skill_v6"]["run_count"] == 2
        assert by_case["delta_score"] == 0.25
    assert summary["by_kind"]["flawed"]["baseline"]["run_count"] == 8
    assert summary["by_kind"]["valid"]["skill_v6"]["run_count"] == 4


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
        async def review(
            self, problem: DesignProblem, skill: ConceptSelectionSkill | None
        ) -> AnalysisAnswer:
            return AnalysisAnswer(result="設計の評価")

    class FakeJudge:
        async def judge(self, problem: JudgingProblem) -> EvaluationResult:
            case = next(
                case
                for case in CASES
                if case.problem.description in problem.description
            )
            return EvaluationResult(
                judgments=[
                    CriterionJudgment(
                        criterion_id=identifier,
                        verdict="missing",
                        evidence=None,
                        reason="No evidence.",
                    )
                    for identifier in case.criterion_ids
                ]
            )

    monkeypatch.setattr(runner, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "DesignReviewService", FakeGenerator)
    monkeypatch.setattr(runner, "DesignEvaluationService", FakeJudge)

    report = await runner.evaluate(model="gpt-6-luna", repeats=1)
    assert configured == [
        entry
        for _ in range(12)
        for entry in [("gpt-6-luna", "none"), ("openai/gpt-6.1-sol", "medium")]
    ]
    assert report["model_reasoning_effort"] == "none"
    summary = cast(dict[str, Any], report["summary"])
    assert summary["delta_score"] == 0.0



def test_default_judge_model_resolves_to_openai() -> None:
    model, provider, _, _ = get_llm_provider(runner.DEFAULT_JUDGE_MODEL)
    assert (model, provider) == ("gpt-6.1-sol", "openai")


@pytest.mark.asyncio
async def test_zero_repeats_is_rejected() -> None:
    with pytest.raises(ValueError, match="repeats must be at least 1"):
        await runner.evaluate(model="test-model", repeats=0)
