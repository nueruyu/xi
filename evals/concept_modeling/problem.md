# Concept Modeling: Incident Response

## Application scope

Operational failure handling involves multiple systems and activities. The application being modeled is responsible for coordinating and tracking responses to operational problems, not for handling the entire process from anomaly detection to system repair.

An external monitoring system detects anomalies and produces reports containing the affected system, observed condition, and observation time. This application receives these reports and uses their contents to determine which reports concern the same operational problem. Multiple reports may concern the same problem. The reports themselves are not modified by this application.

The monitoring system also sends notifications directly to staff. Notification messages and their delivery information are not received, referenced, or managed by this application.

This application handles the work of organizing responses, assigning investigators, tracking response progress, and recording restoration information.

Monitoring, notification delivery, actual system repair, and staff account administration are responsibilities of other systems.

## Change use cases

1. **Open a response.** An operator reviews the reports and their contents, decides which occurrences belong to the same operational problem, and registers a response to coordinate the work for them.
2. **Associate a later report.** When another report arrives, an operator compares its contents with the ongoing response and associates the relevant report with that response. The monitoring report is not edited.
3. **Assign an investigator.** An operator selects a person to investigate the response, replaces that person when responsibility changes, or clears the assignment. An operator and an investigator may be the same person.
4. **Begin investigation.** The investigator starts work and the response changes from `not_started` to `investigating`.
5. **Record restoration.** A team member records when an affected system was restored and what was restored. This can happen before all response work is finished.
6. **Complete the response.** Once the remaining response work is finished, the response changes to `completed`.

## Modeling task

Identify the necessary and sufficient concepts for the processing performed by **this application**, within the responsibilities and boundaries defined above.

Consider all information the application needs to read, use, or change to fulfill its use cases.

Include concepts with their own distinct meaning in the target processing, even when they could be represented as attributes of other concepts. Do not automatically enumerate every attribute.

Do not include concepts merely because they appear in the broader workflow involving other systems. Conversely, a concept managed by another system may still be necessary if this application uses its information.

Select from the following candidates only. Omit unnecessary candidates and avoid duplicate meanings.

{candidates}

Classify each selected concept by its **role in the described processing** (not by whether the real-world subject can ever change):

- `managed_entity`: This application manages changes to the identified subject's state.
- `entity_reference`: The processing needs to identify a subject managed elsewhere, but does not need its other attributes.
- `entity_snapshot`: The processing needs to identify a subject managed elsewhere **and** read its other attributes. The representation is not itself changed here.
- `value`: A date, status, description, or other simple or composite value whose meaning does not depend on independent identity.

For each selected concept, include a free-text reason explaining why it is necessary for the specified processing and why its chosen kind fits. The reason is collected for debugging and is not graded.

Return only the selected candidate names, kinds, and reasons. Do not propose implementation design.
