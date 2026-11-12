from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from hashlib import sha256
from typing import Any, cast

import pytest
from litellm import get_llm_provider
from xi_core.skills.concept_selection import ConceptSelectionSkill

from evals.concept_modeling import run as runner
from evals.concept_modeling.case import (
    CASE_BY_ID,
    CASES,
    INFERENCE_SUITE_ID,
    SUITE_ID,
)
from evals.concept_modeling.contracts import (
    CriterionJudgment,
    DesignAnswer,
    DesignProblem,
    EvaluationResult,
    JudgingProblem,
)
from evals.concept_modeling.legacy_inference import (
    CriterionJudgment as LegacyCriterionJudgment,
)
from evals.concept_modeling.legacy_inference import (
    EvaluationResult as LegacyEvaluationResult,
)
from evals.concept_modeling.legacy_inference import (
    JudgingProblem as LegacyJudgingProblem,
)


@pytest.mark.parametrize("case_id", tuple(CASE_BY_ID))
@pytest.mark.asyncio
async def test_only_selected_case_is_compared_with_private_llm_judging(
    monkeypatch: pytest.MonkeyPatch, case_id: str
) -> None:
    sessions: list[str] = []
    generator_calls: list[str] = []
    judge_calls: list[str] = []
    scope_settings: list[tuple[str, str | None]] = []
    case = CASE_BY_ID[case_id]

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
        async def design(
            self, problem: DesignProblem, skill: ConceptSelectionSkill | None
        ) -> DesignAnswer:
            assert problem == case.problem
            assert case.criteria_text not in problem.description
            assert all(id_ not in problem.description for id_ in case.criterion_ids)
            condition = "baseline" if skill is None else "skill_v6"
            if skill is not None:
                assert skill.guidance == runner.read_skill().guidance
            generator_calls.append(condition)
            return DesignAnswer(result=f"{case.id} {condition} code")

    class FakeJudge:
        async def judge(self, problem: JudgingProblem) -> EvaluationResult:
            assert case.problem.description in problem.description
            assert case.criteria_text in problem.description
            assert case.judge_template != problem.description
            assert runner.read_skill().guidance not in problem.description
            for other in CASES:
                if other.id != case.id:
                    assert other.criteria_text not in problem.description
            condition = (
                "skill_v6"
                if f"{case.id} skill_v6 code" in problem.description
                else "baseline"
            )
            assert f"{case.id} {condition} code" in problem.description
            judge_calls.append(condition)
            rating = 4 if condition == "skill_v6" else 2
            return EvaluationResult(
                judgments=[
                    CriterionJudgment(
                        criterion_id=id_,
                        rating=rating,
                        evidence=f"{case.id} {condition} code",
                        reason="Reasoned comparison with quality anchors",
                    )
                    for id_ in case.criterion_ids
                ]
            )

    class FakeLegacyJudge:
        async def judge(self, problem: LegacyJudgingProblem) -> LegacyEvaluationResult:
            assert case.id == "inference_refactoring"
            assert case.problem.description in problem.description
            assert case.criteria_text in problem.description
            assert "For each private criterion, return exactly one verdict:" in (
                problem.description
            )
            condition = (
                "skill_v6"
                if f"{case.id} skill_v6 code" in problem.description
                else "baseline"
            )
            judge_calls.append(condition)
            supported = 2 if condition == "skill_v6" else 1
            return LegacyEvaluationResult(
                judgments=[
                    LegacyCriterionJudgment(
                        criterion_id=identifier,
                        verdict="satisfied" if i < supported else "missing",
                        evidence=(
                            f"{case.id} {condition} code" if i < supported else None
                        ),
                        reason="Original binary evaluation",
                    )
                    for i, identifier in enumerate(case.criterion_ids)
                ]
            )

    monkeypatch.setattr(runner, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "DesignGenerationService", FakeGenerator)
    monkeypatch.setattr(runner, "DesignEvaluationService", FakeJudge)
    monkeypatch.setattr(runner, "LegacyDesignGenerationService", FakeGenerator)
    monkeypatch.setattr(runner, "LegacyDesignEvaluationService", FakeLegacyJudge)

    report = await runner.evaluate(
        model="test-model", repeats=2, case_id=case_id, judge_model="test-judge"
    )
    expected = ["baseline", "skill_v6", "baseline", "skill_v6"]
    assert generator_calls == judge_calls == expected
    assert len(sessions) == len(set(sessions)) == 8
    assert sum(name.startswith("xi-design-gen-") for name in sessions) == 4
    assert sum(name.startswith("xi-design-judge-") for name in sessions) == 4
    assert scope_settings == [
        entry
        for _ in range(4)
        for entry in [("test-model", None), ("test-judge", "medium")]
    ]

    assert report["suite_id"] == (
        INFERENCE_SUITE_ID if case_id == "inference_refactoring" else SUITE_ID
    )
    assert report["case_id"] == case_id
    assert report["model"] == "test-model"
    assert report["judge_model"] == "test-judge"
    assert report["judge_reasoning_effort"] == "medium"
    assert report["model_reasoning_effort"] is None
    assert report["repeats_per_condition_per_case"] == 2
    assert report["skill_version"] == "v6"
    assert (
        report["judge_prompt_sha256"]
        == sha256(case.judge_template.encode()).hexdigest()
    )
    assert (
        report["skill_sha256"]
        == sha256(runner.read_skill().guidance.encode()).hexdigest()
    )

    case_meta = cast(list[dict[str, Any]], report["cases"])
    assert len(case_meta) == 1
    assert case_meta[0]["id"] == case.id
    assert case_meta[0]["criterion_ids"] == list(case.criterion_ids)
    assert (
        case_meta[0]["problem_sha256"]
        == sha256(case.problem.description.encode()).hexdigest()
    )
    assert (
        case_meta[0]["criteria_sha256"]
        == sha256(case.criteria_text.encode()).hexdigest()
    )

    runs = cast(list[dict[str, Any]], report["runs"])
    assert len(runs) == 4
    assert [run["case_id"] for run in runs] == [case_id] * 4
    assert [run["condition"] for run in runs] == expected
    assert [run["iteration"] for run in runs] == [1, 1, 2, 2]
    assert runs[0]["answer"] == f"{case_id} baseline code"
    assert runs[1]["answer"] == f"{case_id} skill_v6 code"
    assert runs[1]["judgments"][0]["criterion_id"] == case.criterion_ids[0]
    expected_baseline, expected_skill = (
        (0.25, 0.5) if case_id == "inference_refactoring" else (2.0, 4.0)
    )
    assert runs[0]["grade"]["score"] == expected_baseline
    assert runs[1]["grade"]["score"] == expected_skill
    assert "judge_input_sha256" in runs[0]

    summary = cast(dict[str, Any], report["summary"])
    assert summary["baseline"]["mean_score"] == expected_baseline
    assert summary["skill_v6"]["mean_score"] == expected_skill
    assert summary["baseline"]["run_count"] == 2
    assert summary["skill_v6"]["run_count"] == 2
    assert summary["delta_score"] == round(expected_skill - expected_baseline, 4)
    assert list(summary["by_case"]) == [case_id]
    assert summary["by_case"][case_id]["baseline"]["run_count"] == 2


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
        async def design(
            self, problem: DesignProblem, skill: ConceptSelectionSkill | None
        ) -> DesignAnswer:
            return DesignAnswer(result="~~~python\nclass Delivery: ...\n~~~")

    class FakeJudge:
        async def judge(self, problem: JudgingProblem) -> EvaluationResult:
            case = CASE_BY_ID["webhook_delivery"]
            assert case.problem.description in problem.description
            return EvaluationResult(
                judgments=[
                    CriterionJudgment(
                        criterion_id=id_,
                        rating=3,
                        evidence="class Delivery",
                        reason="Reasoned assessment",
                    )
                    for id_ in case.criterion_ids
                ]
            )

    monkeypatch.setattr(runner, "LiteLLMClient", FakeClient)
    monkeypatch.setattr(runner, "SessionScope", FakeScope)
    monkeypatch.setattr(runner, "DesignGenerationService", FakeGenerator)
    monkeypatch.setattr(runner, "DesignEvaluationService", FakeJudge)

    report = await runner.evaluate(
        model="gpt-6-luna", repeats=1, case_id="webhook_delivery"
    )
    assert configured == [
        entry
        for _ in range(2)
        for entry in [("gpt-6-luna", "none"), ("openai/gpt-6.1-sol", "medium")]
    ]
    assert report["model_reasoning_effort"] == "none"
    summary = cast(dict[str, Any], report["summary"])
    assert summary["delta_score"] == 0.0


def test_default_judge_model_resolves_to_openai() -> None:
    model, provider, _, _ = get_llm_provider(runner.DEFAULT_JUDGE_MODEL)
    assert (model, provider) == ("gpt-6.1-sol", "openai")


@pytest.mark.asyncio
async def test_invalid_selection_and_zero_repeats_are_rejected() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        await runner.evaluate(model="test-model", repeats=0, case_id="webhook_delivery")
    with pytest.raises(ValueError, match="Unknown design case"):
        await runner.evaluate(model="test-model", repeats=1, case_id="missing_case")
