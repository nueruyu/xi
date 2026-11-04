from pathlib import Path
from typing import Literal

import pytest
from pydantic import ValidationError

from evals.concept_modeling.case import (
    CASE_ID,
    CRITERIA_TEXT,
    CRITERION_IDS,
    JUDGE_TEMPLATE,
    PROBLEM,
    judging_problem,
)
from evals.concept_modeling.contracts import (
    AnalysisAnswer,
    CriterionJudgment,
    EvaluationResult,
)
from evals.concept_modeling.grading import grade


Verdict = Literal["satisfied", "missing", "contradicted", "uncertain"]


def test_case_hides_rubric_and_predefined_concept_candidates() -> None:
    assert CASE_ID == "theater_props_fragmented_requirements_v1"
    assert len(CRITERION_IDS) == len(set(CRITERION_IDS)) == 12
    assert CRITERION_IDS == (
        "P01",
        "P02",
        "P03",
        "P04",
        "P05",
        "P06",
        "C01",
        "C02",
        "C03",
        "C04",
        "C05",
        "C06",
    )
    assert "{candidates}" not in PROBLEM.description
    assert "P01" not in PROBLEM.description
    assert "C01" not in PROBLEM.description
    assert "## 評価条件" not in PROBLEM.description
    assert "## 関係者からの発言" in PROBLEM.description
    assert "明示されていない要件や概念を合理的に推測" in PROBLEM.description

    source = Path(__file__).parents[1]
    assert PROBLEM.description == (source / "problem.md").read_text("utf-8")
    assert CRITERIA_TEXT == (source / "criteria.md").read_text("utf-8")
    assert JUDGE_TEMPLATE == (source / "judge.md").read_text("utf-8")


def test_judging_prompt_uses_answer_and_private_rubric() -> None:
    answer = AnalysisAnswer(result="独自の分析結果。")
    judged = judging_problem(answer).description
    assert PROBLEM.description in judged
    assert answer.result in judged
    assert CRITERIA_TEXT in judged
    assert "{answer}" not in judged
    assert "{criteria}" not in judged
    assert "{problem}" not in judged


def test_free_text_result_requires_only_one_field() -> None:
    assert AnalysisAnswer(result="自由記述で概念を説明する。").result
    with pytest.raises(ValidationError):
        AnalysisAnswer.model_validate({"concepts": []})
    with pytest.raises(ValidationError):
        AnalysisAnswer.model_validate({"result": "", "concepts": []})
    assert "result" in AnalysisAnswer.model_json_schema()["required"]


def _evaluation(
    changes: dict[str, Verdict] | None = None,
) -> EvaluationResult:
    changes = changes or {}
    return EvaluationResult(
        judgments=[
            CriterionJudgment(
                criterion_id=criterion_id,
                verdict=changes.get(criterion_id, "satisfied"),
                evidence="回答中の具体的な表現"
                if changes.get(criterion_id, "satisfied")
                in ("satisfied", "contradicted")
                else None,
                reason="根拠に基づく判断",
            )
            for criterion_id in CRITERION_IDS
        ]
    )


def test_complete_evaluation_scores_one() -> None:
    result = grade(_evaluation(), CRITERION_IDS)
    assert result.satisfied == 12
    assert result.total == 12
    assert result.score == result.lower_bound == result.upper_bound == 1.0
    assert result.uncertain == result.contradicted == result.missing == 0


def test_missing_and_contradicted_are_not_satisfied() -> None:
    result = grade(
        _evaluation({"P01": "missing", "C02": "contradicted"}), CRITERION_IDS
    )
    assert result.satisfied == 10
    assert result.missing == result.contradicted == 1
    assert result.score == result.lower_bound == result.upper_bound == 0.8333


def test_uncertain_is_not_silently_scored_as_zero() -> None:
    result = grade(_evaluation({"P01": "uncertain"}), CRITERION_IDS)
    assert result.uncertain == 1
    assert result.score is None
    assert result.lower_bound == 0.9167
    assert result.upper_bound == 1.0


def test_missing_or_duplicate_criterion_id_rejected() -> None:
    original = _evaluation()
    with pytest.raises(ValueError, match="exactly once"):
        grade(EvaluationResult(judgments=original.judgments[1:]), CRITERION_IDS)
    with pytest.raises(ValueError, match="exactly once"):
        grade(
            EvaluationResult(
                judgments=[*original.judgments[:-1], original.judgments[0]]
            ),
            CRITERION_IDS,
        )
    with pytest.raises(ValueError, match="unique"):
        grade(original, (*CRITERION_IDS, "P01"))


def test_positive_verdict_requires_evidence() -> None:
    response = _evaluation()
    response.judgments[0].evidence = None
    with pytest.raises(ValueError, match="Missing evidence"):
        grade(response, CRITERION_IDS)


def test_evaluator_verdict_is_constrained() -> None:
    with pytest.raises(ValidationError):
        CriterionJudgment.model_validate(
            {
                "criterion_id": "P01",
                "verdict": "partial",
                "evidence": None,
                "reason": "不許可",
            }
        )
