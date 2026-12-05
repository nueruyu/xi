# agent-context

Provider-independent context construction and bounded incremental summarization.
The caller supplies candidate entries in descending detail order, priorities,
and a context budget. The builder reserves required entries at their minimum
acceptable detail, then selects the richest representation that fits for each
entry in priority order. Optional entries can be omitted; selected entries stay
in source order and the context reports how many candidates were omitted.

Summarization takes source records, an inference callback over structured
batches, and a callback measuring the caller's complete model input. Prompt
composition and provider calls belong to the caller. The library never reads or
writes conversation history, schedules jobs, or calls a provider directly.
The default token estimate uses UTF-8 bytes divided by three and can be replaced
with a caller-supplied estimator.
