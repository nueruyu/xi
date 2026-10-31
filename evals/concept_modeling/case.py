from typing import get_args

from .contracts import (
    AttributeName,
    ConceptName,
    ModelingProblem,
    OperationName,
    RelationName,
)

CASE_ID = "incident_response_v1"

PROBLEM = ModelingProblem(
    description=(
        "This application tracks the work of responding to operational failures; "
        "it is not a monitoring or notification delivery system. An external "
        "monitoring system produces an immutable detection record whenever it "
        "observes an anomaly. Each record has an identifier, a detector, an "
        "affected resource, a detection timestamp, and the observed condition. "
        "Its root cause is not necessarily known at detection time. The monitoring "
        "system separately delivers notifications to operations staff. Multiple "
        "detection records may concern the same failure. Operations staff register "
        "a single follow-up work item for related records, attach records to it, "
        "and optionally assign an investigator. The work item progresses through "
        "not_started, investigating, and completed. An investigator starts work, "
        "records a restoration timestamp and a restoration note, then completes "
        "the work item. An operations staff member and an investigator are roles "
        "that may be held by the same person. Only the currently assigned "
        "investigator is recorded; the person who registered the work is not. "
        "User accounts are managed elsewhere. "
        "This application neither generates or changes detection records nor "
        "delivers notifications, restores the affected system, or manages accounts. "
        "Model the relevant concepts and their facts, behaviors, and relations. "
        "Do not design a user interface, software classes, or file layout."
    ),
    concept_options=get_args(ConceptName),
    attribute_options=get_args(AttributeName),
    operation_options=get_args(OperationName),
    relation_options=get_args(RelationName),
)
