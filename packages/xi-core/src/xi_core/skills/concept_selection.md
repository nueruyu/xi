# Domain Concept Selection

Use these principles to identify the business concepts required by an application's stated use cases. They apply to reading, presenting, deciding, and changing information; let each use case determine what the model must represent.

1. **Trace business information.** For each use case, distinguish facts that must be read or presented, decisions that depend on them, and business state that must be changed, if any. Do not derive requirements from nouns in background context.
2. **Identify distinct business meanings.** Retain a concept when it represents a business subject, fact, or rule the use cases need to distinguish. Mentioning an activity does not imply an independently tracked object or lifecycle.
3. **Determine how subjects are used.** Distinguish managing a subject's state from only identifying it or consulting additional facts about it. A subject can change elsewhere while its local representation stays immutable; identity, immutability, and local state management are distinct.
4. **Avoid unsupported containers.** Attributes grouped for storage, presentation, or transfer do not automatically form a separate business concept. Require a business reason for a new wrapper, record, or independently managed subject.
5. **Exclude implementation mechanisms.** Persistence structures, transfer shapes, services, framework constructs, and processing mechanisms are not business concepts simply because an implementation needs them. Include one only if it has its own meaning in the stated business domain.
6. **Check coverage and minimality.** Trace every selected concept to a necessary business meaning. Verify that the set covers the required facts, decisions, and changes. Remove synonyms, unsupported concepts, and redundant representations.
