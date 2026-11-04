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

from .case import (
    CASE_ID,
    CRITERIA_TEXT,
    CRITERION_IDS,
    JUDGE_TEMPLATE,
    PROBLEM,
    judging_problem,
)
from .grading import Grade, grade
from .inference import ConceptEvaluationService, ConceptModelingService

SKILL_VERSION = "v6"
DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_JUDGE_MODEL = "gpt-5.4-mini"
LUNA_REASONING_EFFORT = "none"
JUDGE_REASONING_EFFORT = "medium"


def read_skill() -> ConceptSelectionSkill:
    """Read the packaged, task-independent modeling guidance."""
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


async def evaluate(
    model: str, repeats: int, judge_model: str = DEFAULT_JUDGE_MODEL
) -> dict[str, object]:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")

    skill = read_skill()
    runs: list[dict[str, object]] = []
    averages: dict[str, dict[str, int | float | None]] = {}

    for condition, active_skill in (("baseline", None), ("skill_v6", skill)):
        grades: list[Grade] = []
        for iteration in range(1, repeats + 1):
            scope = _model_scope(model)
            async with scope.session(session_id=f"xi-concept-gen-{uuid4().hex}"):
                answer = await ConceptModelingService().model(PROBLEM, active_skill)

            judge_input = judging_problem(answer)
            judge_scope = _judge_scope(judge_model)
            async with judge_scope.session(
                session_id=f"xi-concept-judge-{uuid4().hex}"
            ):
                evaluation = await ConceptEvaluationService().judge(judge_input)

            result = grade(evaluation, CRITERION_IDS)
            grades.append(result)
            runs.append(
                {
                    "condition": condition,
                    "iteration": iteration,
                    "answer": answer.result,
                    "judgments": evaluation.model_dump(mode="json")["judgments"],
                    "grade": asdict(result),
                    "judge_input_sha256": sha256(
                        judge_input.description.encode("utf-8")
                    ).hexdigest(),
                }
            )
        averages[condition] = _summarize(grades)

    baseline_score = averages["baseline"]["mean_score"]
    skill_score = averages["skill_v6"]["mean_score"]
    return {
        "case_id": CASE_ID,
        "model": model,
        "model_reasoning_effort": (
            LUNA_REASONING_EFFORT if model == DEFAULT_MODEL else None
        ),
        "judge_model": judge_model,
        "judge_reasoning_effort": JUDGE_REASONING_EFFORT,
        "repeats_per_condition": repeats,
        "skill_version": SKILL_VERSION,
        "criterion_ids": list(CRITERION_IDS),
        "task_sha256": sha256(PROBLEM.description.encode("utf-8")).hexdigest(),
        "criteria_sha256": sha256(CRITERIA_TEXT.encode("utf-8")).hexdigest(),
        "judge_prompt_sha256": sha256(JUDGE_TEMPLATE.encode("utf-8")).hexdigest(),
        "skill_sha256": sha256(skill.guidance.encode("utf-8")).hexdigest(),
        "runs": runs,
        "summary": {
            "baseline": averages["baseline"],
            "skill_v6": averages["skill_v6"],
            "delta_score": (
                round(skill_score - baseline_score, 4)
                if isinstance(baseline_score, float)
                and isinstance(skill_score, float)
                else None
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Concept analysis evaluation")
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/concept-eval.json")
    )
    parser.add_argument("--repeats", type=int, default=5)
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
