# Concept Extraction and Integration

Analyze processes within the target domain and identify the necessary and sufficient concepts and relationships that make those processes possible, without omissions or excess.

A concept is something with a distinct meaning in the target domain, such as a thing, event, state, relationship, or process. Concepts are not limited to data or models; they also include operations and behaviors.

The boundaries of a concept depend on the processes through which it is observed. Any one process reveals only certain aspects of a concept.

Integrate the aspects revealed by multiple processes to derive conceptual boundaries and structures appropriate to the target domain and the purpose of the analysis.

Do not attempt to reproduce the entire target domain. Focus on identifying the meanings and properties needed for the processes in scope, at an appropriate level of detail.

## 1. Extract concepts from each process

Analyze each process in scope to identify the concepts that compose it and the aspects of those concepts required by that process.

### 1.1. Determine the meaning of the process

For each process, establish:

- **Purpose:** What is the process intended to accomplish?
- **Inputs:** What is required for the process to take place?
- **Decisions:** What conditions or information determine its decisions?
- **Behavior:** What does it do, and what does it change?
- **Outcome:** What becomes true or is achieved as a result?

Treat the process itself as a concept.

If necessary, break a process down into the operations that compose it. Do not decompose it into details unrelated to the purpose of the analysis.

### 1.2. Identify the concepts that compose the process

For each process, identify the things, events, states, relationships, operations, and other concepts needed for it to take place.

Consider:

- **Actor:** Who or what performs the process?
- **Subject:** What does the process act upon?
- **Information:** What must be identified, read, or compared?
- **State:** What states are involved?
- **Relationships:** Which concepts are connected, and how?
- **Outcome:** What is created, changed, or established?

Derive not only concepts explicitly stated in the requirements but also those implicitly necessary for the process.

For an implicit concept, identify exactly what part of the required process could not take place without it.

Do not introduce concepts merely because they are common in the target domain when their necessity has not been established.

### 1.3. Identify each concept's role and required aspects

For every concept extracted from a process, determine its role in that process and which aspects of it are required.

**Identity**

- Must individual subjects be distinguished from one another?
- Must the same subject be identified consistently over time?
- Is independent identity unnecessary, so that a value or property is sufficient?

**Information access**

- Is identifying the subject sufficient?
- Which attributes or states must be read?
- What information is needed for comparisons or decisions?

**State and change**

- Is the subject's state read?
- Is the subject's state changed?
- Does the state transition itself have a distinct meaning?

**Relationships**

- Are relationships with other concepts read?
- Are relationships created, changed, or removed?
- Does a relationship itself require independent identity?

**Necessity**

- Which part of the process does the concept make possible?
- What would be lost if the concept were absent?
- Is the concept itself required, or only some information about it?

Do not confuse the nature of a subject with the role it plays in a particular process.

### 1.4. Clarify each concept's meaning and boundaries

For each concept observed through a process, assess:

- **Meaning:** What does the concept represent?
- **Distinctness:** Does it have a meaning distinguishable from other concepts?
- **Granularity:** Has it been delineated at the level of detail needed by the process?
- **Conceptual layer:** Is it a concept of the target domain, or merely a means of representing or implementing one?
- **Independence from representation:** Is its meaning being identified without depending on its name or a particular implementation form?

At this stage, record the aspects of each concept visible through the individual process.

Do not assume that concepts with the same name are necessarily the same concept.

## 2. Integrate concepts across processes

Compare the concepts and their aspects extracted from individual processes to derive their broader boundaries within the target domain.

### 2.1. Determine correspondences between concepts

For concepts appearing in different processes, determine whether they represent different aspects of the same concept.

Consider:

- **Meaning:** Do they represent the same thing, event, state, or relationship?
- **Identity continuity:** Are they treated as the same subject across processes?
- **Roles:** Can their different roles be explained as aspects of one concept?
- **Information:** Are the required pieces of information shared or complementary?
- **Responsibility:** Can their responsibilities across processes be explained consistently as those of one concept?

Do not merge concepts solely because they share a name. Consider merging concepts with different names when they express the same meaning.

### 2.2. Integrate the aspects of corresponding concepts

When concepts are determined to be the same, combine the aspects required by their different processes.

- Consolidate the identity requirements.
- Combine the information required by each process.
- Organize the states and their changes.
- Integrate relationships with other concepts.
- Reconcile the roles played across processes.

For example, a subject may require only identification in one process but also require attribute access in another. The integrated concept must account for both requirements.

Do not simply add up role classifications made for individual processes. Determine the nature and role of the integrated concept from the combined requirements.

### 2.3. Decide when to integrate or separate concepts

Determine whether different aspects belong to one concept or should be treated as separate concepts.

**Factors supporting integration**

- They refer to the same subject.
- Their meanings and responsibilities are consistent.
- Their required information and states can be combined without contradiction.
- Separating them would not introduce an independent meaning or responsibility.

**Factors supporting separation**

- They refer to different subjects despite having the same name.
- Their meanings or responsibilities differ.
- They have independent identities or state changes.
- Combining them would mix meanings that belong to different concepts.

Large differences in required information can indicate different conceptual boundaries.

However, do not separate concepts based on differences in information alone. Make the decision in light of meaning, identity, and responsibility.

### 2.4. Determine the integrated conceptual structure

Use the resulting integrations and separations to determine the conceptual structure needed within the target domain.

- Which concepts have independent meanings?
- Which concepts compose other concepts?
- What relationships exist between concepts?
- Which states and values must be represented?
- Which processes and behaviors are needed as distinct concepts?

When representing a concept as a data model, determine its kind and necessary information from its integrated role.

Do not equate the conceptual structure with a particular class design or implementation method.

## 3. Verify necessity, sufficiency, and boundaries

Verify that the resulting conceptual structure represents the processes in scope without omissions or excess.

### 3.1. Completeness

- Can every process in scope be explained through the necessary concepts and relationships?
- Are any necessary information, identities, or state changes missing?
- Have any implicit but indispensable concepts been overlooked?

### 3.2. Necessity

- Can the processes requiring each concept be identified?
- What would be lost if that concept were removed?
- Could other concepts represent the same meaning without omission or excess?

Do not conclude that a concept is unnecessary merely because its name or a separate model representing it could be removed.

### 3.3. Consistency of identity and boundaries

- Has the same subject been split unnecessarily?
- Have different subjects or meanings been merged incorrectly?
- Are the boundaries of responsibilities and states consistent?
- Can the reasons for integrating or separating concepts be explained?

### 3.4. Accuracy of roles

- Are identity-only subjects distinguished from subjects whose attributes must be read?
- Is changing a subject's state distinguished from changing a relationship to that subject?
- Are concepts needing independent identity distinguished from those representable as values?
- Are the roles within individual processes distinguished from the nature of the integrated concept?

### 3.5. Elimination of unnecessary concepts

- Does the structure include concepts unnecessary for the processes?
- Were any concepts added merely because they commonly occur in the domain?
- Is the same meaning represented more than once?
- Have details or implementation mechanisms outside the purpose of the analysis been introduced?

## 4. Evaluation criteria

Evaluate the quality of concept extraction and integration not only from the final list of concepts, but also from the judgments made at each stage.

| Aspect evaluated | Criteria |
| --- | --- |
| Process analysis | Were the purpose, inputs, decisions, behavior, and outcomes of each process identified appropriately? |
| Concept extraction | Were the explicitly and implicitly necessary concepts identified? |
| Role identification | Were identity, information access, state changes, and relationships assessed correctly? |
| Concept correspondence | Were concepts expressing the same meaning across processes matched correctly? |
| Integration and separation | Were boundaries determined appropriately from meaning, identity, and responsibility? |
| Final structure | Are all necessary concepts present, without unnecessary or duplicate concepts? |

When the justification for a decision is unclear, ask:

**If this concept were merged, separated, or removed, how would the meanings or behaviors required by the processes in scope change?**

If that change cannot be explained concretely, reconsider the concept's necessity or boundaries.

## Core principles

Treat each process as a composition of concepts, and identify the aspects of those concepts required by that process.

Integrate or separate the aspects revealed by different processes according to meaning, identity, and responsibility.

Derive a conceptual structure whose boundaries are necessary and sufficient for the target domain and the purpose of the analysis.
