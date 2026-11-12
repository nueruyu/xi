from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.concept_modeling.case import (
    CASE_BY_ID,
    CASES,
    INFERENCE_SUITE_ID,
    JUDGE_TEMPLATE,
    SUITE_ID,
    judging_problem,
)
from evals.concept_modeling.contracts import (
    CriterionJudgment,
    DesignAnswer,
    EvaluationResult,
)
from evals.concept_modeling.grading import grade
from evals.concept_modeling.legacy_inference import (
    CriterionJudgment as LegacyCriterionJudgment,
)
from evals.concept_modeling.legacy_inference import (
    EvaluationResult as LegacyEvaluationResult,
)
from evals.concept_modeling.legacy_inference import (
    grade as legacy_grade,
)

IDS = CASES[0].criterion_ids


def test_registered_cases_have_neutral_problems_and_private_dimensions() -> None:
    assert SUITE_ID == "concept_design_quality_v5"
    assert set(CASE_BY_ID) == {
        "inference_refactoring",
        "webhook_delivery",
        "document_review_publication",
    }
    assert [case.id for case in CASES] == list(CASE_BY_ID)
    assert len({id_ for case in CASES for id_ in case.criterion_ids}) == 12

    for case in CASES:
        assert len(case.criterion_ids) == 4
        if case.id == "webhook_delivery":
            assert "~~~python" not in case.problem.description
            assert "利用者は通知を受け取るイベントの種類を選択できる" in (
                case.problem.description
            )
            assert "通知に失敗した場合は再試行したい" in (case.problem.description)
            assert "必要最小限のPythonコード" in case.problem.description
            assert "## Reference answer:" in case.criteria_text
            assert "The same event can produce independent deliveries" in (
                case.criteria_text
            )
            assert "## Reference answer:" not in case.problem.description
            assert all(
                term not in case.problem.description
                for term in ("Repository", "Endpoint", "Delivery", "永続化", "履歴")
            )
        elif case.id == "document_review_publication":
            assert "~~~python" not in case.problem.description
            assert "審査中も資料の編集は続けられ" in case.problem.description
            assert "複数の審査が進行する" in case.problem.description
            assert "公開されている内容は変わらない" in case.problem.description
            assert "それまでの審査結果は残る" in case.problem.description
            assert "必要最小限のPythonコード" in case.problem.description
            assert "## 正解となる概念構造" in case.criteria_text
            assert "資料と特定時点の内容" in case.criteria_text
            assert "## 正解となる概念構造" not in case.problem.description
            assert all(
                term not in case.problem.description
                for term in (
                    "Document",
                    "Revision",
                    "Snapshot",
                    "Publication",
                    "ライフサイクル",
                    "スナップショット",
                )
            )
        else:
            assert "~~~python" in case.problem.description
            assert "## 質問" in case.problem.description
            assert "最初から設計・実装" in case.problem.description
            assert "主要部分の Python コード" in case.problem.description
            assert "必要最小限の Python コード" not in case.problem.description
            assert "修正コスト" in case.problem.description
            assert "Private criteria: inference_refactoring_code_v2" in (
                case.criteria_text
            )
            assert INFERENCE_SUITE_ID == "inference_refactoring_code_v2"
        assert "どのようにリファクタリングしますか" not in (case.problem.description)
        assert all(
            term not in case.problem.description
            for term in ("抽象化", "命名", "責務", "間違っている箇所")
        )
        assert all(id_ not in case.problem.description for id_ in case.criterion_ids)
        directory = Path(__file__).parents[1] / "cases" / case.id
        assert case.problem.description == (directory / "problem.md").read_text("utf-8")
        assert case.criteria_text == (directory / "criteria.md").read_text("utf-8")


def test_workflow_has_dropdown_and_runs_selected_case_only_by_default() -> None:
    workflow = (Path(__file__).parents[3] / ".github/workflows/llm-e2e.yml").read_text(
        "utf-8"
    )
    assert "concept_case:" in workflow
    assert "type: choice" in workflow
    assert "default: document_review_publication" in workflow
    for case in CASES:
        assert f"          - {case.id}" in workflow
    assert '--case "$CONCEPT_CASE"' in workflow
    assert workflow.count("if: " + chr(36) + "{{ inputs.include_other_e2e }}") == 2
    assert "default: false" in workflow


def test_judge_receives_only_the_selected_case_rubric_and_answer() -> None:
    assert "reference answer as the target for correctness" in JUDGE_TEMPLATE
    for case in CASES:
        answer = DesignAnswer(result="~~~python\nclass Runner: ...\n~~~")
        judged = judging_problem(case, answer).description
        assert case.problem.description in judged
        assert answer.result in judged
        assert case.criteria_text in judged
        assert JUDGE_TEMPLATE != judged
        if case.id == "inference_refactoring":
            assert case.judge_template != JUDGE_TEMPLATE
            assert "For each private criterion, return exactly one verdict:" in judged
        else:
            assert case.judge_template == JUDGE_TEMPLATE
        assert all(
            placeholder not in judged
            for placeholder in ("{problem}", "{answer}", "{criteria}")
        )
        for other in CASES:
            if case.id != other.id:
                assert other.criteria_text not in judged


def test_free_form_design_result_requires_one_field() -> None:
    assert DesignAnswer(result="~~~python\nasync def run(): ...\n~~~").result
    with pytest.raises(ValidationError):
        DesignAnswer.model_validate({"concepts": []})
    with pytest.raises(ValidationError):
        DesignAnswer.model_validate({"result": "", "concepts": []})


def _evaluation(ratings: dict[str, int | None] | None = None) -> EvaluationResult:
    ratings = ratings or {}
    return EvaluationResult(
        judgments=[
            CriterionJudgment(
                criterion_id=id_,
                rating=ratings.get(id_, 4),
                evidence="Evidence from design"
                if ratings.get(id_, 4) is not None
                else None,
                reason="Qualitative comparison with scale anchors",
            )
            for id_ in IDS
        ]
    )


def test_quality_ratings_are_averaged_not_passed_or_failed() -> None:
    result = grade(
        _evaluation(dict(zip(IDS, (2, 3, 4, 5), strict=True))),
        IDS,
    )
    assert result.total == 4
    assert result.rating_sum == 14
    assert result.score == result.lower_bound == result.upper_bound == 3.5
    assert result.unrated == 0


def test_reasonable_but_imprecise_design_receives_intermediate_rating() -> None:
    result = grade(_evaluation(dict.fromkeys(IDS, 3)), IDS)
    assert result.score == 3.0


def test_unratable_dimension_keeps_score_bounds() -> None:
    result = grade(_evaluation({IDS[0]: None}), IDS)
    assert result.unrated == 1
    assert result.score is None
    assert result.lower_bound == 3.25
    assert result.upper_bound == 4.25


def test_missing_or_duplicate_dimension_id_rejected() -> None:
    original = _evaluation()
    with pytest.raises(ValueError, match="exactly once"):
        grade(EvaluationResult(judgments=original.judgments[1:]), IDS)
    with pytest.raises(ValueError, match="exactly once"):
        grade(
            EvaluationResult(
                judgments=[*original.judgments[:-1], original.judgments[0]]
            ),
            IDS,
        )
    with pytest.raises(ValueError, match="unique"):
        grade(original, (*IDS, IDS[0]))


def test_high_rating_requires_specific_design_evidence() -> None:
    response = _evaluation()
    response.judgments[0].evidence = None
    with pytest.raises(ValueError, match="Missing design evidence"):
        grade(response, IDS)


def test_ratings_outside_quality_scale_are_rejected() -> None:
    for invalid in (0, 6):
        with pytest.raises(ValidationError):
            CriterionJudgment.model_validate(
                {
                    "criterion_id": IDS[0],
                    "rating": invalid,
                    "evidence": None,
                    "reason": "Outside 1-5",
                }
            )



def test_restored_inference_binary_grading() -> None:
    ids = CASE_BY_ID["inference_refactoring"].criterion_ids
    judgment = LegacyEvaluationResult(
        judgments=[
            LegacyCriterionJudgment(
                criterion_id=identifier,
                verdict=verdict,
                evidence="code" if verdict in ("satisfied", "contradicted") else None,
                reason="Evidence from code",
            )
            for identifier, verdict in zip(
                ids, ("satisfied", "missing", "contradicted", "satisfied"), strict=True
            )
        ]
    )
    result = legacy_grade(judgment, ids)
    assert result.score == result.lower_bound == result.upper_bound == 0.5
    assert (result.satisfied, result.missing, result.contradicted) == (2, 1, 1)


def test_restored_inference_uncertainty_bounds() -> None:
    ids = CASE_BY_ID["inference_refactoring"].criterion_ids
    judgment = LegacyEvaluationResult(
        judgments=[
            LegacyCriterionJudgment(
                criterion_id=identifier,
                verdict="uncertain" if i == 0 else "satisfied",
                evidence=None if i == 0 else "code",
                reason="Evidence from code",
            )
            for i, identifier in enumerate(ids)
        ]
    )
    result = legacy_grade(judgment, ids)
    assert result.score is None
    assert result.lower_bound == 0.75
    assert result.upper_bound == 1.0
