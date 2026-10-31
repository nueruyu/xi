# Incident-response concept-selection oracle (v2)

This file documents a deliberately limited, human-reviewed scoring hypothesis.
It is not a universal ontology. It must never be supplied to `@infer`.

## Required meanings

- `incoming_signal`: exactly one of `alert`, `notification`; kind `entity`.
  The input does not disambiguate an incoming alert from a delivered message
  sufficiently to grade their names separately. Duplicate selections are extra.
- `response_case`: exactly one of `incident`, `incident_case`,
  `incident_response`; kind `entity`. The answer does not include concept
  definitions, so `incident` may reasonably denote the managed response case.
- `assigned_person`: `assignee`; kind `entity`, `value`, or `entity|value`.
  The context requires the assigned role but not one implementation of identity.
- `response_state`: `response_status`; kind `value`.

## Admissible but not required

- `operator`: any kind; an operational role may be modeled explicitly.
- `restoration_record`: `value`; restoration time and note may form a value.
- `monitored_resource`: any kind; the external affected resource may be referenced.
- `investigation`: `value`; a description of the investigation may be a value,
  but a separately tracked investigation entity is not required.
- `response_history`: `value`; the restoration history may form a value,
  but independent timeline entities are not specified.

These choices are *neutral* for selection precision/recall; if selected,
classification is still checked. Neutrality is necessary because the current
input and output do not uniquely determine their inclusion. A neutral choice
is not an endorsement of every possible implementation.

## Outside this application's necessary concept set

- `monitoring`: observation itself belongs to the external monitoring platform.
- `issue`: overly generic compared with the incident-response work item.
- `delivery`: notification delivery is external.
- `triage`: no independently managed prioritization or triage result is required.
- `user`: account/person management is external; use the assigned role.
- `monitoring_rule`: monitoring configuration is external.
- `assignment`: no separate assignment-history lifecycle is required.
- `bug_fix`: software bug fixing is not the work item being managed.
- `detector`: detector definition/lifecycle is external.
- `task`: generic work item duplicates the more specific response case.
- `evidence`: collecting/maintaining evidence is not requested.
- `recovery_operation`: actual recovery operations are out of scope.
- `investigation_result`: no separate investigation-result record is requested.
- `account`: account management is external.

## Limits

The oracle assesses one task and one restricted candidate vocabulary.
It cannot prove that a chosen class design or label is the unique best model.
It does not evaluate attributes, operations, ownership, interfaces, or code.
It must not be made stricter merely to force the model toward one favorite answer.
