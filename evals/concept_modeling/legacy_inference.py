from sefios import domain
from xi_core.skills.concept_selection import ConceptSelectionSkill

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .contracts import DesignAnswer, DesignProblem


@dataclass(frozen=True, slots=True)
class JudgingProblem:
    """Original task, generated refactoring, and private evaluation criteria."""

    description: str


class CriterionJudgment(BaseModel):
    """Semantic judgment for one private criterion."""

    model_config = ConfigDict(extra="forbid")
    criterion_id: str = Field(description="Identifier of the evaluation criterion.")
    verdict: Literal["satisfied", "missing", "contradicted", "uncertain"] = Field(
        description="Whether the answer meets the criterion."
    )
    evidence: str | None = Field(
        description="A short passage quoted from the answer, or null if absent."
    )
    reason: str = Field(
        min_length=1, description="Why the evidence supports the verdict."
    )


class EvaluationResult(BaseModel):
    """Judgments returned by the independent evaluation model."""

    model_config = ConfigDict(extra="forbid")
    judgments: list[CriterionJudgment] = Field(
        description="One judgment per supplied criterion."
    )



@dataclass(frozen=True, slots=True)
class Grade:
    """Deterministic score of a semantic evaluator's fixed judgments."""

    satisfied: int
    missing: int
    contradicted: int
    uncertain: int
    total: int
    score: float | None
    lower_bound: float
    upper_bound: float

    @property
    def unrated(self) -> int:
        return self.uncertain


def grade(evaluation: EvaluationResult, criterion_ids: tuple[str, ...]) -> Grade:
    """Validate the rubric coverage and score only the evaluator's verdicts."""
    expected = set(criterion_ids)
    if not criterion_ids or len(expected) != len(criterion_ids):
        raise ValueError("Expected a nonempty set of unique criterion IDs")

    actual = [item.criterion_id for item in evaluation.judgments]
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError("Evaluation must judge each criterion exactly once")

    counts = {
        "satisfied": 0,
        "missing": 0,
        "contradicted": 0,
        "uncertain": 0,
    }
    for item in evaluation.judgments:
        counts[item.verdict] += 1
        if item.verdict in ("satisfied", "contradicted") and not (
            item.evidence and item.evidence.strip()
        ):
            raise ValueError(f"Missing evidence for {item.criterion_id}")

    total = len(expected)
    satisfied = counts["satisfied"]
    uncertain = counts["uncertain"]
    return Grade(
        satisfied=satisfied,
        missing=counts["missing"],
        contradicted=counts["contradicted"],
        uncertain=uncertain,
        total=total,
        score=round(satisfied / total, 4) if not uncertain else None,
        lower_bound=round(satisfied / total, 4),
        upper_bound=round((satisfied + uncertain) / total, 4),
    )

infer = domain("xi.design_boundary_eval").infer


class DesignGenerationService:
    """Design the described inference mechanism."""

    @infer
    async def design(
        self, problem: DesignProblem, skill: ConceptSelectionSkill | None
    ) -> DesignAnswer:
        """Design the supplied mechanism from scratch in Python.

        Present the main code and explain the design. Ignore compatibility,
        modification costs, and other implementation constraints.
        Apply the supplied skill's guidance only when one is present.
        """
        ...


class DesignEvaluationService:
    """Independently assess a proposed design using private criteria."""

    @infer
    async def judge(self, problem: JudgingProblem) -> EvaluationResult:
        """Assess each criterion using only the supplied answer and rubric.

        Follow the judging rules and return structured judgments.
        Do not add criteria or compute a total score.
        """
        ...
