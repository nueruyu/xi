from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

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
    "operator",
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
    "monitored_resource",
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
    """The business context and task presented to the inference."""

    description: str


class ConceptSelection(BaseModel):
    """A selected business concept and its task-defined modeling role."""

    model_config = ConfigDict(extra="forbid")
    name: ConceptName
    kind: ModelKind


class ModelingAnswer(BaseModel):
    """The structured concept selections returned by the model."""

    model_config = ConfigDict(extra="forbid")
    concepts: list[ConceptSelection]
