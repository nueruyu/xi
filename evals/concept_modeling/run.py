import argparse
import asyncio
import json
import os
from dataclasses import asdict
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from sefios import SessionScope
from xi_core.skills.concept_selection import ConceptSelectionSkill
from xi_core.skills.operation_elaboration import OperationElaborationSkill

from .case import CASE_ID, OPERATIONS_PROBLEM, PROBLEM, with_operations
from .contracts import OperationAnalysis
from .grading import Grade, grade
from .inference import ConceptModelingService

SKILL_VERSION = "v3"
OPERATION_SKILL_VERSION = "v1"


def read_skill() -> ConceptSelectionSkill:
    """Read the packaged, task-independent modeling guidance."""
    guidance = (
        files("xi_core.skills")
        .joinpath("concept_selection.md")
        .read_text(encoding="utf-8")
    )
    return ConceptSelectionSkill(guidance=guidance)


def read_operation_skill() -> OperationElaborationSkill:
    """Read the packaged guidance for elaborating use-case operations."""
    guidance = (
        files("xi_core.skills")
        .joinpath("operation_elaboration.md")
        .read_text(encoding="utf-8")
    )
    return OperationElaborationSkill(guidance=guidance)


async def evaluate(model: str, repeats: int) -> dict[str, object]:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    loaded_skill = read_skill()
    operation_skill = read_operation_skill()
    runs: list[dict[str, object]] = []
    averages: dict[str, dict[str, float]] = {}

    for condition in ("baseline", "skill_v3", "skill_v3_two_stage"):
        active_skill = None if condition == "baseline" else loaded_skill
        grades: list[Grade] = []
        for iteration in range(1, repeats + 1):
            operation_analysis: OperationAnalysis | None = None
            modeling_problem = PROBLEM
            if condition == "skill_v3_two_stage":
                scope = SessionScope(model=model, max_steps=6)
                async with scope.session(session_id=f"xi-concept-eval-{uuid4().hex}"):
                    operation_analysis = await ConceptModelingService().elaborate(
                        OPERATIONS_PROBLEM, operation_skill
                    )
                modeling_problem = with_operations(operation_analysis)

            scope = SessionScope(model=model, max_steps=6)
            async with scope.session(session_id=f"xi-concept-eval-{uuid4().hex}"):
                answer = await ConceptModelingService().model(
                    modeling_problem, active_skill
                )
            result = grade(answer)
            grades.append(result)
            run: dict[str, object] = {
                "condition": condition,
                "iteration": iteration,
                "answer": answer.model_dump(mode="json"),
                "grade": {**asdict(result), "score": result.score},
            }
            if operation_analysis is not None:
                run["operation_analysis"] = operation_analysis.model_dump(mode="json")
                run["augmented_task_sha256"] = sha256(
                    modeling_problem.description.encode("utf-8")
                ).hexdigest()
            runs.append(run)

        averages[condition] = {
            metric: round(sum(getattr(item, metric) for item in grades) / repeats, 4)
            for metric in ("selection_f1", "kind_accuracy", "joint_f1")
        }

    return {
        "case_id": CASE_ID,
        "model": model,
        "repeats_per_condition": repeats,
        "skill_version": SKILL_VERSION,
        "operation_skill_version": OPERATION_SKILL_VERSION,
        "task_sha256": sha256(PROBLEM.description.encode("utf-8")).hexdigest(),
        "skill_sha256": sha256(loaded_skill.guidance.encode("utf-8")).hexdigest(),
        "operation_skill_sha256": sha256(
            operation_skill.guidance.encode("utf-8")
        ).hexdigest(),
        "operation_task_sha256": sha256(
            OPERATIONS_PROBLEM.description.encode("utf-8")
        ).hexdigest(),
        "runs": runs,
        "summary": {
            "baseline": averages["baseline"],
            "skill_v3": averages["skill_v3"],
            "skill_v3_two_stage": averages["skill_v3_two_stage"],
            "delta_joint_f1": round(
                averages["skill_v3"]["joint_f1"] - averages["baseline"]["joint_f1"],
                4,
            ),
            "delta_two_stage_vs_skill_v3_joint_f1": round(
                averages["skill_v3_two_stage"]["joint_f1"]
                - averages["skill_v3"]["joint_f1"],
                4,
            ),
            "delta_two_stage_vs_baseline_joint_f1": round(
                averages["skill_v3_two_stage"]["joint_f1"]
                - averages["baseline"]["joint_f1"],
                4,
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Update concept modeling evaluation")
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/concept-eval.json")
    )
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is required")
    model = os.environ.get("XI_E2E_MODEL", "gpt-4o-mini")
    report = asyncio.run(evaluate(model, args.repeats))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
