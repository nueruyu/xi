# agent-context

Provider-independent context construction and bounded incremental summarization.
Implement ContextSource to enumerate lightweight entries and load a requested
representation on demand. Entries identify ordered alternatives, priorities and
required information. The builder reserves required minimums, then loads the
richest representation that fits in priority order. It does not load entries
whose metadata cannot fit. Optional entries may be omitted; results retain
source order and report omissions. The source can use read_excerpt to load
bounded original records and indicate that more records remain.

Summarization takes source records, an inference callback over structured
batches, and a callback measuring the caller's complete model input. Prompt
composition, storage access and provider calls belong to the caller. The default
token estimate uses UTF-8 bytes divided by three and can be replaced with a
caller-supplied estimator.
