# agent-context

Provider-independent context construction and bounded incremental summarization.
The caller supplies source records, an inference callback, and the context
budget. The library never reads or writes conversation history, schedules jobs,
or calls a provider directly. Context construction fails explicitly rather than
silently discarding records when the budget is exceeded.
