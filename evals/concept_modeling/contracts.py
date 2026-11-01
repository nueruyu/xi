from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ConceptName = Literal[
    "alert",
    "monitoring",
    "incident",
    "notification",
    "investigation",
    "issue",
    "assignee",
    "delivery",
    "response_status",
    "incident_case",
    "restoration_record",
    "triage",
    "user",
    "monitoring_rule",
    "incident_response",
    "assignment",
    "bug_fix",
    "detector",
    "task",
    "evidence",
    "recovery_operation",
    "investigation_result",
    "account",
    "response_history",
    "database",
    "table",
    "dto",
    "command",
    "service",
    "entity",
    "restoration_time",
    "restoration_description",
]
ModelKind = Literal[
    "managed_entity",
    "entity_reference",
    "entity_snapshot",
    "value",
]


@dataclass(frozen=True, slots=True)
class ModelingProblem:
    """The processing context and task presented to the inference."""

    # Rendered specification, modeling task, and candidate choices.
    description: str


class ConceptSelection(BaseModel):
    """A selected concept and its task-defined modeling role."""

    model_config = ConfigDict(extra="forbid")
    name: ConceptName = Field(
        description="The selected concept's name from the supplied candidates."
    )
    kind: ModelKind = Field(
        description="The selected concept's role, using the problem's classification."
    )
    reason: str = Field(
        min_length=1,
        description=(
            "Free-text reason for selecting this concept and assigning this role "
            "in the specified processing."
        ),
    )


class ModelingAnswer(BaseModel):
    """The structured concept selections returned by the model."""

    model_config = ConfigDict(extra="forbid")
    concepts: list[ConceptSelection] = Field(
        description="The concepts selected for the supplied modeling problem."
    )


class Operation(BaseModel):
    """An operation and the information it requires."""

    model_config = ConfigDict(extra="forbid")
    description: str = Field(
        min_length=1,
        description="The concrete operation performed by the target process.",
    )
    reads: list[str] = Field(
        description="Existing information read or compared to carry out the operation.",
    )
    changes: list[str] = Field(
        description="Information or state created, changed, recorded, or associated.",
    )


class UseCaseOperations(BaseModel):
    """Concrete processing required by one specified use case."""

    model_config = ConfigDict(extra="forbid")
    name: str = Field(
        min_length=1,
        description="The use case name from the supplied specification.",
    )
    operations: list[Operation] = Field(
        description="Concrete application operations and their information needs.",
    )


class OperationAnalysis(BaseModel):
    """The processing breakdown of the specified use cases."""

    model_config = ConfigDict(extra="forbid")
    use_cases: list[UseCaseOperations] = Field(
        description="All use cases and their concrete operations, in the given order.",
    )
