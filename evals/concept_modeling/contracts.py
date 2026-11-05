from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field


@dataclass(frozen=True, slots=True)
class DesignProblem:
    """Code and instructions supplied to the model being evaluated."""

    description: str


@dataclass(frozen=True, slots=True)
class JudgingProblem:
    """Original task, generated design, and private quality dimensions."""

    description: str


class DesignAnswer(BaseModel):
    """Python design proposal and explanation."""

    model_config = ConfigDict(extra="forbid")
    result: str = Field(
        min_length=1,
        description="Python code for the proposed design and its rationale.",
    )


class CriterionJudgment(BaseModel):
    """Qualitative rating for one case-specific design dimension."""

    model_config = ConfigDict(extra="forbid")
    criterion_id: str = Field(description="Identifier of the evaluation dimension.")
    rating: int | None = Field(
        ge=1,
        le=5,
        description="Conceptual design quality from 1 (poor) to 5 (exceptional); null when unratable.",
    )
    evidence: str | None = Field(
        description="A brief verbatim quote from the proposed answer, or null if absent."
    )
    reason: str = Field(
        min_length=1, description="Why the design deserves this rating."
    )


class EvaluationResult(BaseModel):
    """Judgments returned by the independent evaluation model."""

    model_config = ConfigDict(extra="forbid")
    judgments: list[CriterionJudgment] = Field(
        description="One 1–5 rating per supplied dimension."
    )
