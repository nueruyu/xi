from collections.abc import Hashable
from dataclasses import dataclass
from typing import TypeVar

from .contracts import ModelingAnswer

T = TypeVar("T", bound=Hashable)

_EXPECTED = ModelingAnswer.model_validate(
    {
        "concepts": [
            {
                "name": "alert",
                "kind": "external_record",
                "attributes": [
                    "alert_id",
                    "detector_id",
                    "monitored_resource_id",
                    "detected_at",
                    "observed_condition",
                ],
                "operations": [],
            },
            {
                "name": "incident_case",
                "kind": "managed",
                "attributes": [
                    "case_id",
                    "related_alert_ids",
                    "assignee_id",
                    "response_status",
                    "restored_at",
                    "restoration_notes",
                ],
                "operations": [
                    "link_alert",
                    "assign_investigator",
                    "start_investigation",
                    "record_restoration",
                    "complete_response",
                ],
            },
            {
                "name": "assignee",
                "kind": "role",
                "attributes": ["person_id"],
                "operations": [],
            },
        ],
        "relations": ["case_references_alerts", "case_references_assignee"],
    }
)


def _canonical(name: str) -> str:
    return "incident_case" if name == "incident" else name


def _f1(actual: set[T], expected: set[T]) -> float:
    if not actual and not expected:
        return 1.0
    if not actual or not expected:
        return 0.0
    return round(2 * len(actual & expected) / (len(actual) + len(expected)), 4)


@dataclass(frozen=True, slots=True)
class Grade:
    concept_f1: float
    attribute_f1: float
    operation_f1: float
    relation_f1: float
    exact: bool

    @property
    def mean(self) -> float:
        return round(
            (self.concept_f1 + self.attribute_f1 + self.operation_f1 + self.relation_f1)
            / 4,
            4,
        )


def grade(answer: ModelingAnswer) -> Grade:
    names = [_canonical(node.name) for node in answer.concepts]
    duplicate_concepts = len(names) != len(set(names))
    duplicate_attributes = any(
        len(node.attributes) != len(set(node.attributes)) for node in answer.concepts
    )
    duplicate_operations = any(
        len(node.operations) != len(set(node.operations)) for node in answer.concepts
    )
    duplicate_relations = len(answer.relations) != len(set(answer.relations))

    expected_concepts = {
        (_canonical(node.name), node.kind) for node in _EXPECTED.concepts
    }
    actual_concepts = {(_canonical(node.name), node.kind) for node in answer.concepts}
    expected_attributes = {
        (_canonical(node.name), attribute)
        for node in _EXPECTED.concepts
        for attribute in node.attributes
    }
    actual_attributes = {
        (_canonical(node.name), attribute)
        for node in answer.concepts
        for attribute in node.attributes
    }
    expected_operations = {
        (_canonical(node.name), operation)
        for node in _EXPECTED.concepts
        for operation in node.operations
    }
    actual_operations = {
        (_canonical(node.name), operation)
        for node in answer.concepts
        for operation in node.operations
    }

    concept_f1 = 0.0 if duplicate_concepts else _f1(actual_concepts, expected_concepts)
    attribute_f1 = (
        0.0 if duplicate_attributes else _f1(actual_attributes, expected_attributes)
    )
    operation_f1 = (
        0.0 if duplicate_operations else _f1(actual_operations, expected_operations)
    )
    relation_f1 = (
        0.0
        if duplicate_relations
        else _f1(set(answer.relations), set(_EXPECTED.relations))
    )
    scores = (concept_f1, attribute_f1, operation_f1, relation_f1)
    return Grade(*scores, exact=all(score == 1.0 for score in scores))
