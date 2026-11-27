from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.concept_modeling.case import (
    CASES,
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

IDS = CASES[0].criterion_ids


def test_single_case_has_private_criteria_and_neutral_prompt() -> None:
    assert SUITE_ID == "inference_refactoring_code_v2"
    assert len(CASES) == 1
    assert CASES[0].id == "inference_refactoring"
    assert CASES[0].criterion_ids == ("M01", "A01", "R01", "C01")

    for case in CASES:
        assert len(case.criterion_ids) == 4
        assert "~~~python" in case.problem.description
        assert "## Question" in case.problem.description
        assert "cost of changes" in case.problem.description
        assert "main Python code" in case.problem.description
        assert "for each invocation" in case.problem.description
        assert "from scratch" in case.problem.description
        assert "How would you refactor" not in (case.problem.description)
        assert all(
            term not in case.problem.description
            for term in ("abstraction", "naming", "responsibility", "what is wrong")
        )
        assert "criteria" not in case.problem.description
        assert all(id not in case.problem.description for id in case.criterion_ids)
        directory = Path(__file__).parents[1] / "cases" / case.id
        assert case.problem.description == (directory / "problem.md").read_text("utf-8")
        assert case.criteria_text == (directory / "criteria.md").read_text("utf-8")


def test_judge_receives_only_relevant_private_rubric_and_answer() -> None:
    for case in CASES:
        answer = DesignAnswer(result="~~~python\nclass Runner: ...\n~~~")
        judged = judging_problem(case, answer).description
        assert case.problem.description in judged
        assert answer.result in judged
        assert case.criteria_text in judged
        assert JUDGE_TEMPLATE != judged
        assert all(
            placeholder not in judged
            for placeholder in ("{problem}", "{answer}", "{criteria}")
        )


def test_free_text_result_requires_one_field() -> None:
    assert DesignAnswer(result="~~~python\nasync def run(): ...\n~~~").result
    with pytest.raises(ValidationError):
        DesignAnswer.model_validate({"concepts": []})
    with pytest.raises(ValidationError):
        DesignAnswer.model_validate({"result": "", "concepts": []})
    assert "result" in DesignAnswer.model_json_schema()["required"]


def _evaluation(changes: dict[str, str] | None = None) -> EvaluationResult:
    changes = changes or {}
    return EvaluationResult(
        judgments=[
            CriterionJudgment.model_validate(
                {
                    "criterion_id": criterion_id,
                    "verdict": changes.get(criterion_id, "satisfied"),
                    "evidence": "Specific wording from the answer"
                    if changes.get(criterion_id, "satisfied")
                    in ("satisfied", "contradicted")
                    else None,
                    "reason": "Judgment supported by evidence",
                }
            )
            for criterion_id in IDS
        ]
    )


def test_complete_evaluation_scores_one() -> None:
    result = grade(_evaluation(), IDS)
    assert result.satisfied == result.total == 4
    assert result.score == result.lower_bound == result.upper_bound == 1.0
    assert result.uncertain == result.contradicted == result.missing == 0


def test_missing_and_contradicted_are_not_satisfied() -> None:
    result = grade(_evaluation({IDS[0]: "missing", IDS[1]: "contradicted"}), IDS)
    assert result.satisfied == 2
    assert result.missing == result.contradicted == 1
    assert result.score == result.lower_bound == result.upper_bound == 0.5


def test_uncertain_is_not_silently_scored_as_zero() -> None:
    result = grade(_evaluation({IDS[0]: "uncertain"}), IDS)
    assert result.uncertain == 1
    assert result.score is None
    assert result.lower_bound == 0.75
    assert result.upper_bound == 1.0


def test_missing_or_duplicate_criterion_id_rejected() -> None:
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


def test_positive_verdict_requires_evidence() -> None:
    response = _evaluation()
    response.judgments[0].evidence = None
    with pytest.raises(ValueError, match="Missing evidence"):
        grade(response, IDS)


def test_evaluator_verdict_is_constrained() -> None:
    with pytest.raises(ValidationError):
        CriterionJudgment.model_validate(
            {
                "criterion_id": IDS[0],
                "verdict": "partial",
                "evidence": None,
                "reason": "Not allowed",
            }
        )
