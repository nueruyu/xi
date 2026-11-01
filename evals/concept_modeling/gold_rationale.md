# Incident Response Update Modeling: Oracle v6

This oracle evaluates the model roles needed by the stated change use cases, not the full identity or lifecycle of real-world subjects. It is an evaluation hypothesis, not a universal model. Never supply this document or grading code to the model during inference.

## Required meanings

| Meaning | Candidate | Kind | Rationale |
| --- | --- | --- | --- |
| `incoming_report` | `alert` | `entity_snapshot` | An operator distinguishes individual anomaly reports and examines their affected system, observation, and time, without changing the reports. |
| `response_case` | `incident_case` | `managed_entity` | The response work item is created and later updated with assignment, status, and restoration information. |
| `investigator` | `assignee` | `entity_reference` | Reassigning the investigator changes the responsible person referenced by the case, not the person's own state. |
| `response_state` | `response_status` | `value` | The response's progress is a value, not a separately identified subject. |
| `restoration_time` | `restoration_time` | `value` | The update requires the time of restoration. |
| `restoration_description` | `restoration_description` | `value` | The update requires information about what was restored. |

There are six required meanings and six accepted names. Each candidate has the meaning stated in `candidates.md`; no names are treated as aliases.

## Excluded candidates

- `incident`: an operational problem, not the managed response work item described by `incident_case`. No separate change to the problem itself is required.
- `incident_response`: the work carried out to address a problem, not a separately modeled response work item for these changes.
- `monitoring`, `monitoring_rule`, `detector`: monitoring activity and its configuration occur outside the target application.
- `notification`, `delivery`: the separately delivered messages and their transmission are not the anomaly reports examined by the operator.
- `investigation`, `triage`, `investigation_result`: activities or results without a separate model needed for the specified case changes.
- `issue`, `task`: generic problem/work concepts that add nothing required beyond the response case.
- `user`, `account`: user and account management are outside this application's scope.
- `assignment`: a separate assignment model is not required to replace or clear the case's investigator.
- `bug_fix`, `recovery_operation`: changing software or performing recovery actions is outside the target application's scope.
- `evidence`: collecting or tracking evidence is not specified.
- `response_history`: these changes do not require a separately modeled timeline.
- `restoration_record`: the specified restoration information has no independently required meaning or responsibility beyond the time and description in this case. This is not a rule against records in other cases.
- `database`, `table`, `dto`, `command`, `service`, `entity`: software implementation mechanisms or general modeling categories, rather than concepts specific to the requested changes.

There are 26 excluded candidates. No candidate is optional or excluded from scoring: selecting an excluded candidate is a false positive; omitting a required candidate is a false negative.

## Scoring

Each selected concept includes a free-text `reason` for debugging. It is saved in the evaluation report but does not affect the score or oracle judgments.

Selection F1 measures coverage of the six required names and false positives from excluded names or repeated selections. Conditional kind accuracy measures correctly classified required candidates that were selected. Joint F1 is the primary score; a wrong kind counts as a mismatch as well as incorrect selection or redundancy.

This revision clarifies the application's responsibilities and which external information it uses. The Skill v3, candidate definitions, six use cases, output contract, required concepts, and scoring rules remain unchanged. Treat v6 evaluation results as a separate problem version, not directly comparable to prior scores. Do not revise the gold based on evaluation outputs.
