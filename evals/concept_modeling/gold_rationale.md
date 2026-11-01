# Incident Response Update Modeling: Oracle v3

This oracle evaluates model **roles in the specified changes**, not an object's metaphysical Entity/Value status, physical persistence design, UI representation, or an exhaustive ontology. Never expose this document or the grader to the model during inference. Do not revise these judgments merely because live answers differ.

## Required meanings

| Meaning | Accepted candidate(s) | Kind | Rationale |
| --- | --- | --- | --- |
| `incoming_report` | `alert` | `entity_snapshot` | To select and associate individual monitoring occurrences, the operation must distinguish reports and inspect their affected system, observation, and time. The case does not modify the report. |
| `response_case` | `incident`, `incident_case`, `incident_response` (choose one) | `managed_entity` | The application opens a response and updates its assignment, status, and restoration facts over time. The alternatives may label that same managed subject. |
| `investigator` | `assignee` | `entity_reference` | Assignment changes which person the case references. Changing the relationship does not update the person's own state; this use case requires no personnel attributes for its business decision. |
| `response_state` | `response_status` | `value` | The case's progress is a business value, not an independently tracked subject. |
| `restoration_time` | `restoration_time` | `value` | The restoration timestamp is a business fact written during the update. |
| `restoration_description` | `restoration_description` | `value` | The description is a business fact written during the update. |

The required 6 meanings have 8 accepted names. Both `incident` and `incident_case` in one answer are redundant for this restricted task; count them as one match and one extra selection. They are **not** automatically synonyms in every domain.

## Unscored ambiguities

- `operator`: may be an explicit business actor model in a broader implementation, but no actor-specific permissions or audit semantics are required here.
- `monitored_resource`: could be represented as a separate reference or within the report information; the prompt does not force one representation.

These two candidates neither help nor hurt selection or kind scores when selected once. Their selected names are reported. Duplicate selections still count as errors. The primary metric does **not** reward classifying them, regardless of kind. This deliberate neutral zone should stay small.

## Excluded candidates

- `monitoring`, `monitoring_rule`, `detector`: external monitoring responsibility or setup, not a local change model.
- `notification`, `delivery`: delivery and notice artifacts are not the monitoring reports whose contents drive case changes.
- `investigation`, `triage`, `investigation_result`: activities or outcome abstractions without an independently required business state or distinct update model in these use cases.
- `issue`, `task`: generic substitutes that add no meaning beyond the managed response case.
- `user`, `account`: staff accounts are outside the application.
- `assignment`: an extra assignment record is not required; changing a case's assignee does not create a separately managed assignment subject.
- `bug_fix`, `recovery_operation`: performing repairs is outside this application.
- `evidence`: evidence collection is not a specified use case.
- `response_history`: the given changes do not require a separately modeled response timeline.
- `restoration_record`: a storage-oriented wrapper around the required restoration facts; the task gives it no distinct business meaning or responsibility. This does **not** mean that a restoration record is always a technical artifact in other applications.
- `database`, `table`, `dto`, `command`, `service`, `entity`: generic implementation mechanisms or modeling categories, not application-specific domain concepts within this benchmark.

## Scoring principle

Compute selection and kind diagnostics separately. The primary score is a **joint F1** over the six required meaning-and-kind pairs, with selected forbidden concepts and alias duplicates as false positives. An incorrect kind on an otherwise correct required meaning counts as a joint mismatch. Neutral candidates do not enter either score's numerator or denominator, avoiding the v2 incentive to add optional concepts. Always show selection F1, conditional kind accuracy, and joint F1. A score of 1 means agreement with this documented, restricted oracle only.
