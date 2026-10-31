from typing import get_args

import pytest
from pydantic import ValidationError
from xi_core.skills.concept_boundary import SKILL_V0

from evals.concept_modeling.case import PROBLEM
from evals.concept_modeling.contracts import (
    AttributeName,
    ConceptName,
    ConceptNode,
    ModelingAnswer,
    OperationName,
    RelationName,
)
from evals.concept_modeling.grading import grade


def good_answer() -> ModelingAnswer:
    return ModelingAnswer(
        concepts=[
            ConceptNode(
                name="alert",
                kind="external_record",
                attributes=[
                    "alert_id",
                    "detector_id",
                    "monitored_resource_id",
                    "detected_at",
                    "observed_condition",
                ],
                operations=[],
            ),
            ConceptNode(
                name="incident_case",
                kind="managed",
                attributes=[
                    "case_id",
                    "related_alert_ids",
                    "assignee_id",
                    "response_status",
                    "restored_at",
                    "restoration_notes",
                ],
                operations=[
                    "link_alert",
                    "assign_investigator",
                    "start_investigation",
                    "record_restoration",
                    "complete_response",
                ],
            ),
            ConceptNode(
                name="assignee", kind="role", attributes=["person_id"], operations=[]
            ),
        ],
        relations=["case_references_alerts", "case_references_assignee"],
    )


def test_correct_model_and_name_alias() -> None:
    answer = good_answer()
    assert grade(answer).exact
    assert grade(answer).mean == 1.0
    answer.concepts[1].name = "incident"
    assert grade(answer).exact


def test_order_does_not_affect_grade() -> None:
    answer = good_answer()
    answer.concepts.reverse()
    answer.concepts[1].attributes.reverse()
    answer.relations.reverse()
    assert grade(answer).exact


@pytest.mark.parametrize(
    "change,metric",
    [
        ("wrong_concept", "concept_f1"),
        ("extra_concept", "concept_f1"),
        ("wrong_attribute", "attribute_f1"),
        ("wrong_operation", "operation_f1"),
        ("wrong_relation", "relation_f1"),
        ("duplicate_concept", "concept_f1"),
        ("duplicate_attribute", "attribute_f1"),
        ("duplicate_operation", "operation_f1"),
        ("duplicate_relation", "relation_f1"),
    ],
)
def test_grader_detects_modeling_errors(change: str, metric: str) -> None:
    answer = good_answer()
    if change == "wrong_concept":
        answer.concepts[0].name = "notification"
    elif change == "extra_concept":
        answer.concepts.append(
            ConceptNode(name="triage", kind="managed", attributes=[], operations=[])
        )
    elif change == "wrong_attribute":
        answer.concepts[0].attributes.append("root_cause")
    elif change == "wrong_operation":
        answer.concepts[1].operations.remove("start_investigation")
        answer.concepts.append(
            ConceptNode(
                name="investigation",
                kind="managed",
                attributes=[],
                operations=["start_investigation"],
            )
        )
    elif change == "wrong_relation":
        answer.relations[0] = "case_owns_alert_lifecycle"
    elif change == "duplicate_concept":
        answer.concepts.append(
            ConceptNode(name="incident", kind="managed", attributes=[], operations=[])
        )
    elif change == "duplicate_attribute":
        answer.concepts[0].attributes.append("alert_id")
    elif change == "duplicate_operation":
        answer.concepts[1].operations.append("link_alert")
    else:
        answer.relations.append("case_references_alerts")
    result = grade(answer)
    assert not result.exact
    assert getattr(result, metric) < 1.0


def test_choices_match_schema_and_skill_does_not_leak_answers() -> None:
    assert set(PROBLEM.concept_options) == set(get_args(ConceptName))
    assert set(PROBLEM.attribute_options) == set(get_args(AttributeName))
    assert set(PROBLEM.operation_options) == set(get_args(OperationName))
    assert set(PROBLEM.relation_options) == set(get_args(RelationName))
    instructions = " ".join(
        (*SKILL_V0.identification, *SKILL_V0.responsibility, *SKILL_V0.verification)
    ).lower()
    assert all(
        word not in instructions
        for word in (
            "alert",
            "notification",
            "incident",
            "triage",
            "investigation",
            "assignee",
        )
    )


def test_invalid_candidates_are_rejected() -> None:
    with pytest.raises(ValidationError):
        ConceptNode.model_validate(
            {
                "name": "new_process",
                "kind": "managed",
                "attributes": [],
                "operations": [],
            }
        )
