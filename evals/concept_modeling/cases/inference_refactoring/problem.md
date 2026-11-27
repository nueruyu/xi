# Designing the Inference Process

A Python library uses inference to implement functions decorated with `@infer`.

Function arguments are inputs to inference, and the docstring supplies its
instructions. Inference can call tools and continue using their results.

The following excerpt shows the main parts of the implementation.

~~~python
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class InferenceRun:
    output: FinalResult | ToolCalls


class InferenceAPICall(Protocol):
    async def infer(
        self,
        function: FunctionInfo,
        history: Sequence[HistoryItem],
        tools: ToolRegistry,
    ) -> InferenceRun: ...


class InferenceManager:
    def __init__(
        self,
        func: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
        inference_api_call: InferenceAPICall,
        tools: ToolRegistry,
    ):
        self.function = FunctionInfo.create(func, args, kwargs)
        self.inference_api_call = inference_api_call
        self.tools = tools

    async def run(self) -> Any:
        history = []

        while True:
            inference_run = await self.inference_api_call.infer(
                self.function, history, self.tools
            )

            if isinstance(inference_run.output, FinalResult):
                return inference_run.output.value

            results = await self.tools.execute(inference_run.output.calls)
            history.extend([inference_run, *results])
~~~

An `InferenceManager` is created for each invocation of an `@infer` function.
Supporting type definitions and error handling are omitted.

## Question

How would you design and implement this mechanism from scratch?

Design what you consider the ideal version without considering compatibility
with the existing implementation, the cost of changes, or other
implementation constraints.

Show the main Python code and explain your design decisions.
