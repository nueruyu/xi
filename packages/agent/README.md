# agent

Runs an agent from a model configuration, a prompt and working context, and
ordinary Python tool functions. The caller receives events and generation
previews through an observer and supplies additional user prompts through a
receiver. The package owns tool tasks, execution identity, progress, and
background result delivery. It does not own the application conversation,
workspace, durable history, or tool output storage.

Pydantic AI and Harness are internal implementation details confined to
`agent._pydantic`. The public API uses plain Python data, functions and
application-facing contracts. There is no SDK checkpoint persistence.

Each run owns its live tool executions. Acceptance and start events must be
recorded before the tool function can begin. A lifecycle observation failure is
reported as an execution/cleanup error rather than replaying work. Progress
and generation preview notifications are best-effort. Usage is published as
the run progresses; the history size estimate is calculated only when it ends.
A run drains its tool tasks before returning or propagating an error. Tools
must support cancellation and must not leave detached work behind.

`Agent.run` accepts a typed output for supporting inference
without tools or an additional prompt receiver. Tools and their control machinery
are only created when supplied. Callers without tools or additional prompts may
disable streaming with `stream_events=False`. Model request activity marks each
SDK inference step independently of streaming and reasoning output. Provider
attempts retried within a step stay in the same activity. Model usage and agent
metrics are separate cumulative observations, including on failure.
