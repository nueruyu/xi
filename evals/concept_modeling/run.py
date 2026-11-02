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

from .case import CASE_ID, PROBLEM
from .grading import Grade, grade
from .inference import ConceptModelingService

SKILL_VERSION = "v6"
LUNA_MODEL = "gpt-6-luna"
LUNA_REASONING_EFFORT = "none"


def read_skill() -> ConceptSelectionSkill:
    """Read the packaged, task-independent modeling guidance."""
    guidance = (
        files("xi_core.skills")
        .joinpath("concept_selection.md")
        .read_text(encoding="utf-8")
    )
    return ConceptSelectionSkill(guidance=guidance)


def _session_scope(model: str) -> SessionScope:
    if model == LUNA_MODEL:
        return SessionScope(
            llm_client=LiteLLMClient(
                model=model,
                reasoning_effort=LUNA_REASONING_EFFORT,
            ),
            max_steps=6,
        )
    return SessionScope(model=model, max_steps=6)


async def evaluate(model: str, repeats: int) -> dict[str, object]:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    loaded_skill = read_skill()
    runs: list[dict[str, object]] = []
    averages: dict[str, dict[str, float]] = {}

    for condition, active_skill in (("baseline", None), ("skill_v6", loaded_skill)):
        grades: list[Grade] = []
        for iteration in range(1, repeats + 1):
            scope = _session_scope(model)
            async with scope.session(session_id=f"xi-concept-eval-{uuid4().hex}"):
                answer = await ConceptModelingService().model(PROBLEM, active_skill)
            result = grade(answer)
            grades.append(result)
            runs.append(
                {
                    "condition": condition,
                    "iteration": iteration,
                    "answer": answer.model_dump(mode="json"),
                    "grade": {**asdict(result), "score": result.score},
                }
            )
        averages[condition] = {
            metric: round(sum(getattr(item, metric) for item in grades) / repeats, 4)
            for metric in ("selection_f1", "kind_accuracy", "joint_f1")
        }

    return {
        "case_id": CASE_ID,
        "model": model,
        "reasoning_effort": LUNA_REASONING_EFFORT if model == LUNA_MODEL else None,
        "repeats_per_condition": repeats,
        "skill_version": SKILL_VERSION,
        "task_sha256": sha256(PROBLEM.description.encode("utf-8")).hexdigest(),
        "skill_sha256": sha256(loaded_skill.guidance.encode("utf-8")).hexdigest(),
        "runs": runs,
        "summary": {
            "baseline": averages["baseline"],
            "skill_v6": averages["skill_v6"],
            "delta_joint_f1": round(
                averages["skill_v6"]["joint_f1"] - averages["baseline"]["joint_f1"],
                4,
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Update concept modeling evaluation")
    parser.add_argument(
        "--output", type=Path, default=Path("artifacts/concept-eval.json")
    )
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if not os.environ.get("OPENAI_API_KEY"):
        parser.error("OPENAI_API_KEY is required")
    model = os.environ.get("XI_E2E_MODEL", "gpt-6-luna")
    report = asyncio.run(evaluate(model, args.repeats))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["summary"], ensure_ascii=False))


if __name__ == "__main__":
    main()
