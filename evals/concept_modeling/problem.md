# Concept Modeling: Incident Response

## Application context

The application helps an operations team manage its response to failures affecting multiple systems. An external monitoring platform observes anomalies, provides reports describing the affected system, the observation, and when it occurred, and separately sends notifications to staff. Similar reports may arrive repeatedly, even when they concern the same operational problem.

Monitoring, notification delivery, repair of the affected systems, and staff account administration happen outside this application.

## Change use cases

1. **Open a response.** An operator reviews the reports and their contents, decides which occurrences belong to the same operational problem, and registers a response to coordinate the work for them.
2. **Associate a later report.** When another report arrives, an operator compares its contents with the ongoing response and associates the relevant report with that response. The monitoring report is not edited.
3. **Assign an investigator.** An operator selects a person to investigate the response, replaces that person when responsibility changes, or clears the assignment. An operator and an investigator may be the same person.
4. **Begin investigation.** The investigator starts work and the response changes from `not_started` to `investigating`.
5. **Record restoration.** A team member records when an affected system was restored and what was restored. This can happen before all response work is finished.
6. **Complete the response.** Once the remaining response work is finished, the response changes to `completed`.

## Modeling task

Identify the **necessary and sufficient concepts this application must handle** across the described use cases, whether the processing reads information, uses information to make decisions, or changes state. Include only concepts needed to express the processing, not implementation or presentation mechanisms.

Include a concept when it has its own distinct meaning in the specified processing, even if it could be represented as an attribute of another concept. Do not automatically list every attribute: select only candidates that represent distinct required concepts.

Select from the following candidates only. Omit candidates that are not necessary, and do not select multiple names for the same meaning.

{candidates}

Classify each selected model by its **role in these change use cases** (not by whether the real-world subject can ever change):

- `managed_entity`: This application manages changes to this identified business subject's state.
- `entity_reference`: The operation needs to identify a business subject managed elsewhere, but does not need its other attributes to make the change.
- `entity_snapshot`: The operation needs to identify a business subject managed elsewhere **and** read its other attributes to decide or validate the change. The representation is not itself changed here.
- `value`: A date, status, description, or other simple or composite business value whose meaning does not depend on independent identity.

For each selected concept, include a free-text reason explaining why it is necessary for the specified processing and why its chosen kind fits. The reason is collected for debugging and is not graded.

Return only the selected candidate names, kinds, and reasons. Do not propose implementation design.
