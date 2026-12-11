# agent-context

Provider-independent context construction and bounded incremental summarization.
Implement ContextSource to enumerate lightweight entries and load a requested
representation on demand. Entries identify ordered alternatives, priorities and
required information. The builder reserves required minimums in either
selection strategy:

- `ContextSelectionStrategy.OVERVIEW_FIRST` (default): select compact forms
  in priority order across entries, then attempt progressively richer forms
  in rounds, giving higher-priority entries precedence within each round.
- `ContextSelectionStrategy.DETAIL_FIRST`: select the richest fitting form
  of each entry in priority order before considering the next entry.

Choose a strategy with `ContextBuilder(strategy=...)`. Both strategies
avoid loading entries whose metadata cannot fit. Failed upgrades retain the
previous representation; optional entries may be omitted. Results retain
source order and report omissions. The source can use read_excerpt to load
bounded original records and indicate that more records remain.

Implement Summarizer to generate a summary over each structured batch and
measure the complete model input. It handles bounded batching; prompt
composition, storage access and provider calls belong to the implementation.
Summary content and title limits are measured in Unicode characters (defaults:
1,000 and 60). Input budgeting is independent of the output limits. The default
token estimate uses UTF-8 bytes divided by three and can be replaced with a
caller-supplied estimator.
