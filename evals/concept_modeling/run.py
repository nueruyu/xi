import argparse
import asyncio
import json
import os
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from sefios import SessionScope
from xi_core.skills.concept_boundary import SKILL_V0

from .case import CASE_ID, PROBLEM
from .grading import grade
from .inference import ConceptModelingService


async def evaluate(model: str, repeats: int) -> dict[str, object]:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    runs: list[dict[str, object]] = []
    averages: dict[str, float] = {}

    for condition, skill in (("baseline", None), ("skill_v0", SKILL_V0)):
        scores: list[float] = []
        for iteration in range(1, repeats + 1):
            scope = SessionScope(model=model, max_steps=6)
            async with scope.session(session_id=f"xi-concept-eval-{uuid4().hex}"):
                answer = await ConceptModelingService().model(PROBLEM, skill)
            result = grade(answer)
            scores.append(result.mean)
            runs.append(
                {
                    "condition": condition,
                    "iteration": iteration,
                    "answer": answer.model_dump(mode="json"),
                    "grade": {**asdict(result), "mean": result.mean},
                }
            )
        averages[condition] = round(sum(scores) / len(scores), 4)

    return {
        "case_id": CASE_ID,
        "model": model,
        "repeats_per_condition": repeats,
        "skill_version": "v0",
        "runs": runs,
        "summary": {
            "baseline_mean": averages["baseline"],
            "skill_v0_mean": averages["skill_v0"],
            "delta": round(averages["skill_v0"] - averages["baseline"], 4),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Concept boundary skill evaluation")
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
