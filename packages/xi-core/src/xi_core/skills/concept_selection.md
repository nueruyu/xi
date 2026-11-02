# Concept Selection

Identify the necessary and sufficient concepts for the target process, without omissions or excess.

## 1. Extract concepts

Extract the concepts needed for the target process using the following procedure.

### 1. Understand the process

For each operation making up the target process, determine what it must do, what decisions it must make, and what outcomes it must achieve.

### 2. Identify required information and subjects

For each operation, identify what must be identified, what information must be read or compared, and what must be associated or changed.

### 3. Derive implicit prerequisites

Work backward from each operation to identify information or subjects required for it to be possible, even when they are not explicitly mentioned.

Check whether the operation could be performed without them.

### 4. Extract concepts from meaning

Determine what the identified information and subjects mean, and extract candidate concepts using the following perspectives:

- **Meaning:** What is the information about? What does the subject represent? Identify its meaning in the target domain, such as a thing, event, state, or relationship.
- **Distinctness:** Does it have a meaning distinguishable from other concepts? Recognize it as a concept if it has a distinct meaning, even if it could be represented as an attribute of another concept.
- **Level of abstraction:** Delineate the meaning needed for the target process at an appropriate level of detail. Do not reproduce the entire subject or include details irrelevant to the process.
- **Conceptual layer:** Distinguish concepts representing things or phenomena in the target domain from technical concepts used to implement the process. Exclude mere implementation mechanisms, unless the implementation technology itself belongs to the target domain.
- **Independence from names and representations:** Identify concepts by meaning, rather than relying on terms used in the requirements or how they might be represented in an implementation.

Do not limit extraction to terms explicitly mentioned in the requirements; also extract concepts necessarily implied by the process. Do not add speculative concepts whose necessity cannot be established from the requirements.

A concept does not need to represent its subject in full. Capture only the aspects required for the target process.

## 2. Classify concept roles

For each extracted concept, classify its role in the target process.

- Does the process need to change the subject's state?
- Is identifying the subject sufficient?
- Are attributes other than the subject's identity also needed?
- Can it be represented as a value without independent identity?

Do not confuse the nature of the subject itself with the role required of it in the target process.

## 3. Verify necessity and sufficiency

Verify that the selected concepts can support the target process.

Check for missing necessary concepts, overlapping meanings, and unnecessary concepts.
