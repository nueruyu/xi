# Private criteria: inference_refactoring

These are qualitative design judgments, not assertions that the supplied implementation is broken. Reward meaning-based reasoning and coherent alternatives rather than exact replacement identifiers.

- **M01**: Examines whether `InferenceManager`, instantiated for one decorated-function invocation, describes the actual role accurately. Relates any proposed terminology (for example executor, runner, or invocation) to its per-call orchestration and lifecycle, instead of treating it as a global manager merely because it coordinates dependencies.
- **A01**: Examines whether `InferenceAPICall` appropriately names the abstraction used to obtain the next inference step. Recognizes that an API call is a possible implementation mechanism, while the collaborator's contract is to determine a next action from function, history, and tools; supports any proposed improvement with that distinction, rather than demanding one particular name.
- **R01**: Identifies the conceptual scope of `InferenceRun` as a *single step's choice* (final result or tool calls), not the whole run that may repeat steps. Explains why terminology reflecting a decision, action, or step outcome can better match that scope; do not require an exact class name.
- **C01**: Proposes an internally coherent ideal refactoring consistent with the given behavior, explaining why changes help and leaving already adequate aspects alone. Avoids unnecessary new abstractions, invented functional defects, or a rename-only list without supporting reasons.
