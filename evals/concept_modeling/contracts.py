from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True, slots=True)
class ModelingProblem:
    """Requirements supplied to the model being evaluated."""

    description: str


@dataclass(frozen=True, slots=True)
class JudgingProblem:
    """Requirements, the generated answer, and private evaluation criteria."""

    description: str


class AnalysisAnswer(BaseModel):
    """Unconstrained natural-language analysis from the model."""

    model_config = ConfigDict(extra="forbid")
    result: str = Field(
        min_length=1,
        description="The analysis of required processes, concepts, roles, and relations.",
    )


class CriterionJudgment(BaseModel):
    """Semantic judgment for one predefined private criterion."""

    model_config = ConfigDict(extra="forbid")
    criterion_id: str = Field(description="Identifier of the evaluation criterion.")
    verdict: Literal["satisfied", "missing", "contradicted", "uncertain"] = Field(
        description="Whether the generated answer satisfies the criterion."
    )
    evidence: str | None = Field(
        description="A short passage quoted from the answer, or null if absent."
    )
    reason: str = Field(
        min_length=1, description="Why the evidence supports the verdict."
    )


class EvaluationResult(BaseModel):
    """Judgments returned by the separate evaluator model."""

    model_config = ConfigDict(extra="forbid")
    judgments: list[CriterionJudgment] = Field(
        description="One judgment per supplied criterion."
    )
