from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

ConceptName = Literal[
    "alert",
    "notification",
    "incident",
    "incident_case",
    "triage",
    "investigation",
    "assignee",
    "operator",
    "user",
]
ConceptKind = Literal["managed", "external_record", "role"]
AttributeName = Literal[
    "alert_id",
    "detector_id",
    "monitored_resource_id",
    "detected_at",
    "observed_condition",
    "root_cause",
    "delivery_destination",
    "delivery_status",
    "case_id",
    "related_alert_ids",
    "assignee_id",
    "response_status",
    "restored_at",
    "restoration_notes",
    "person_id",
    "account_credentials",
    "triage_priority",
    "investigation_progress",
]
OperationName = Literal[
    "detect_anomaly",
    "deliver_notification",
    "link_alert",
    "assign_investigator",
    "start_investigation",
    "record_restoration",
    "complete_response",
    "manage_account",
    "change_alert_content",
]
RelationName = Literal[
    "case_references_alerts",
    "case_owns_alert_lifecycle",
    "alert_owns_case",
    "case_references_assignee",
    "case_owns_assignee_identity",
    "investigation_owns_case",
    "notification_owns_alert",
]


@dataclass(frozen=True, slots=True)
class ModelingProblem:
    description: str
    concept_options: tuple[str, ...]
    attribute_options: tuple[str, ...]
    operation_options: tuple[str, ...]
    relation_options: tuple[str, ...]


class ConceptNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ConceptName
    kind: ConceptKind
    attributes: list[AttributeName]
    operations: list[OperationName]


class ModelingAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concepts: list[ConceptNode]
    relations: list[RelationName]
