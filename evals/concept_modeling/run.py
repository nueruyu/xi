import argparse
import asyncio
import json
import os
from dataclasses import asdict
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from sefia_litellm import LiteLLMClient
from sefios import SessionScope
from xi_core.skills.concept_selection import ConceptSelectionSkill

from .case import CASE_BY_ID, INFERENCE_SUITE_ID, SUITE_ID, judging_problem
from .contracts import EvaluationResult
from .grading import Grade, grade
from .inference import DesignEvaluationService, DesignGenerationService
from .legacy_inference import (
    DesignEvaluationService as LegacyDesignEvaluationService,
)
from .legacy_inference import (
    DesignGenerationService as LegacyDesignGenerationService,
)
from .legacy_inference import (
    EvaluationResult as LegacyEvaluationResult,
)
from .legacy_inference import (
    Grade as LegacyGrade,
)
from .legacy_inference import (
    JudgingProblem as LegacyJudgingProblem,
)
from .legacy_inference import (
    grade as legacy_grade,
)

SKILL_VERSION = "v6"
DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_JUDGE_MODEL = "openai/gpt-6.1-sol"
LUNA_REASONING_EFFORT = "none"
JUDGE_REASONING_EFFORT = "medium"


def read_skill() -> ConceptSelectionSkill:
    """Read packaged general-purpose guidance, unchanged across evaluation cases."""
    guidance = (
        files("xi_core.skills")
        .joinpath("concept_selection.md")
        .read_text(encoding="utf-8")
    )
    return ConceptSelectionSkill(guidance=guidance)


def _model_scope(model: str) -> SessionScope:
    if model == DEFAULT_MODEL:
        return SessionScope(
            llm_client=LiteLLMClient(
                model=model,
                reasoning_effort=LUNA_REASONING_EFFORT,
            ),
            max_steps=6,
        )
    return SessionScope(model=model, max_steps=6)


def _judge_scope(model: str) -> SessionScope:
    return SessionScope(
        llm_client=LiteLLMClient(
            model=model,
            reasoning_effort=JUDGE_REASONING_EFFORT,
        ),
        max_steps=6,
    )


def _hash(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4)


def _summarize(grades: list[Grade | LegacyGrade]) -> dict[str, int | float | None]:
    complete = all(item.score is not None for item in grades)
    summary: dict[str, int | float | None] = {
        "mean_score": (
            _mean([item.score for item in grades if item.score is not None])
            if complete
            else None
        ),
        "mean_lower_bound": _mean([item.lower_bound for item in grades]),
        "mean_upper_bound": _mean([item.upper_bound for item in grades]),
        "run_count": len(grades),
    }
    if grades and isinstance(grades[0], LegacyGrade):
        summary["uncertain_judgments"] = sum(
            item.uncertain for item in grades if isinstance(item, LegacyGrade)
        )
        summary["contradicted_judgments"] = sum(
            item.contradicted for item in grades if isinstance(item, LegacyGrade)
        )
    else:
        summary["unrated_judgments"] = sum(item.unrated for item in grades)
    return summary


def _comparison(
    grades: dict[str, list[Grade | LegacyGrade]],
) -> dict[str, object]:
    baseline = _summarize(grades["baseline"])
    skill = _summarize(grades["skill_v6"])
    base_score, skill_score = baseline["mean_score"], skill["mean_score"]
    return {
        "baseline": baseline,
        "skill_v6": skill,
        "delta_score": (
            round(skill_score - base_score, 4)
            if isinstance(base_score, float) and isinstance(skill_score, float)
            else None
        ),
    }


def _blank_grades() -> dict[str, list[Grade | LegacyGrade]]:
    return {"baseline": [], "skill_v6": []}


async def evaluate(
    model: str,
    repeats: int,
    case_id: str,
    judge_model: str = DEFAULT_JUDGE_MODEL,
) -> dict[str, object]:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    if case_id not in CASE_BY_ID:
        raise ValueError(f"Unknown design case: {case_id}")

    case = CASE_BY_ID[case_id]
    skill = read_skill()
    runs: list[dict[str, object]] = []
    all_grades = _blank_grades()
    by_case = {case.id: _blank_grades()}

    for iteration in range(1, repeats + 1):
        for condition, active_skill in (("baseline", None), ("skill_v6", skill)):
            scope = _model_scope(model)
            async with scope.session(session_id=f"xi-design-gen-{uuid4().hex}"):
                generator = (
                    LegacyDesignGenerationService()
                    if case_id == "inference_refactoring"
                    else DesignGenerationService()
                )
                answer = await generator.design(case.problem, active_skill)

            judge_input = judging_problem(case, answer)
            judge_scope = _judge_scope(judge_model)
            async with judge_scope.session(session_id=f"xi-design-judge-{uuid4().hex}"):
                if case_id == "inference_refactoring":
                    evaluation: LegacyEvaluationResult | EvaluationResult = (
                        await LegacyDesignEvaluationService().judge(
                            LegacyJudgingProblem(description=judge_input.description)
                        )
                    )
                else:
                    evaluation = await DesignEvaluationService().judge(judge_input)

            if isinstance(evaluation, LegacyEvaluationResult):
                result = legacy_grade(evaluation, case.criterion_ids)
            else:
                result = grade(evaluation, case.criterion_ids)
            all_grades[condition].append(result)
            by_case[case.id][condition].append(result)
            runs.append(
                {
                    "case_id": case.id,
                    "condition": condition,
                    "iteration": iteration,
                    "answer": answer.result,
                    "judgments": evaluation.model_dump(mode="json")["judgments"],
                    "grade": asdict(result),
                    "judge_input_sha256": _hash(judge_input.description),
                }
            )

    return {
        "suite_id": INFERENCE_SUITE_ID if case_id == "inference_refactoring" else SUITE_ID,
        "case_id": case_id,
        "model": model,
        "model_reasoning_effort": (
            LUNA_REASONING_EFFORT if model == DEFAULT_MODEL else None
        ),
        "judge_model": judge_model,
        "judge_reasoning_effort": JUDGE_REASONING_EFFORT,
        "repeats_per_condition_per_case": repeats,
        "skill_version": SKILL_VERSION,
        "cases": [
            {
                "id": case.id,
                "criterion_ids": list(case.criterion_ids),
                "problem_sha256": _hash(case.problem.description),
                "criteria_sha256": _hash(case.criteria_text),
            }
        ],
        "judge_prompt_sha256": _hash(case.judge_template),
        "skill_sha256": _hash(skill.guidance),
        "runs": runs,
        "summary": {
            **_comparison(all_grades),
            "by_case": {case.id: _comparison(by_case[case.id])},
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Conceptual design quality evaluation")
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/concept-eval.json")
    )
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--case", choices=CASE_BY_ID.keys(), required=True)
    args = parser.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is required")
    model = os.environ.get("XI_E2E_MODEL", DEFAULT_MODEL)
    judge_model = os.environ.get("XI_E2E_JUDGE_MODEL", DEFAULT_JUDGE_MODEL)
    report = asyncio.run(
        evaluate(model, args.repeats, case_id=args.case, judge_model=judge_model)
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
