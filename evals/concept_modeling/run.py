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

from .case import CASES, JUDGE_TEMPLATE, SUITE_ID, judging_problem
from .grading import Grade, grade
from .inference import DesignEvaluationService, DesignReviewService

SKILL_VERSION = "v6"
DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_JUDGE_MODEL = "gpt-6"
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


def _summarize(grades: list[Grade]) -> dict[str, int | float | None]:
    complete = all(item.score is not None for item in grades)
    return {
        "mean_score": (
            _mean([item.score for item in grades if item.score is not None])
            if complete
            else None
        ),
        "mean_lower_bound": _mean([item.lower_bound for item in grades]),
        "mean_upper_bound": _mean([item.upper_bound for item in grades]),
        "uncertain_judgments": sum(item.uncertain for item in grades),
        "contradicted_judgments": sum(item.contradicted for item in grades),
        "run_count": len(grades),
    }


def _comparison(
    grades: dict[str, list[Grade]],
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


def _blank_grades() -> dict[str, list[Grade]]:
    return {"baseline": [], "skill_v6": []}


async def evaluate(
    model: str, repeats: int, judge_model: str = DEFAULT_JUDGE_MODEL
) -> dict[str, object]:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")

    skill = read_skill()
    runs: list[dict[str, object]] = []
    all_grades = _blank_grades()
    by_case = {case.id: _blank_grades() for case in CASES}
    by_kind = {kind: _blank_grades() for kind in ("flawed", "valid")}

    for case in CASES:
        for iteration in range(1, repeats + 1):
            for condition, active_skill in (("baseline", None), ("skill_v6", skill)):
                scope = _model_scope(model)
                async with scope.session(session_id=f"xi-design-gen-{uuid4().hex}"):
                    answer = await DesignReviewService().review(
                        case.problem, active_skill
                    )

                judge_input = judging_problem(case, answer)
                judge_scope = _judge_scope(judge_model)
                async with judge_scope.session(
                    session_id=f"xi-design-judge-{uuid4().hex}"
                ):
                    evaluation = await DesignEvaluationService().judge(judge_input)

                result = grade(evaluation, case.criterion_ids)
                all_grades[condition].append(result)
                by_case[case.id][condition].append(result)
                by_kind[case.kind][condition].append(result)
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
        "suite_id": SUITE_ID,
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
                "kind": case.kind,
                "criterion_ids": list(case.criterion_ids),
                "problem_sha256": _hash(case.problem.description),
                "criteria_sha256": _hash(case.criteria_text),
            }
            for case in CASES
        ],
        "judge_prompt_sha256": _hash(JUDGE_TEMPLATE),
        "skill_sha256": _hash(skill.guidance),
        "runs": runs,
        "summary": {
            **_comparison(all_grades),
            "by_case": {
                case.id: _comparison(by_case[case.id]) for case in CASES
            },
            "by_kind": {
                kind: _comparison(by_kind[kind]) for kind in ("flawed", "valid")
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Conceptual design review evaluation")
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/concept-eval.json")
    )
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is required")
    model = os.environ.get("XI_E2E_MODEL", DEFAULT_MODEL)
    judge_model = os.environ.get("XI_E2E_JUDGE_MODEL", DEFAULT_JUDGE_MODEL)
    report = asyncio.run(evaluate(model, args.repeats, judge_model=judge_model))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
