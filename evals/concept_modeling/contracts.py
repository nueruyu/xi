from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True, slots=True)
class DesignProblem:
    """Code and instructions supplied to the model being evaluated."""

    description: str


@dataclass(frozen=True, slots=True)
class JudgingProblem:
    """Original task, generated refactoring, and private evaluation criteria."""

    description: str


class DesignAnswer(BaseModel):
    """Python design proposal and explanation."""

    model_config = ConfigDict(extra="forbid")
    result: str = Field(
        min_length=1,
        description="Python code for the proposed design and its rationale.",
    )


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
