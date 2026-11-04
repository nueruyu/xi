from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True, slots=True)
class DesignProblem:
    """Requirements and design code supplied to the model under evaluation."""

    description: str


@dataclass(frozen=True, slots=True)
class JudgingProblem:
    """Original problem, generated review, and private evaluation criteria."""

    description: str


class AnalysisAnswer(BaseModel):
    """Free-form review; no preselected defects or concept names."""

    model_config = ConfigDict(extra="forbid")
    result: str = Field(
        min_length=1,
        description="Assessment, conceptual reasons, and minimal corrections if needed.",
    )


class CriterionJudgment(BaseModel):
    """Semantic judgment for one case-specific private criterion."""

    model_config = ConfigDict(extra="forbid")
    criterion_id: str = Field(description="Identifier of the evaluation criterion.")
    verdict: Literal["satisfied", "missing", "contradicted", "uncertain"] = Field(
        description="Whether the review meets the criterion."
    )
    evidence: str | None = Field(
        description="A short passage quoted from the review, or null if absent."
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
