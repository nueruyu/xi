# 推論処理の設計

ある Python ライブラリでは、`@infer` デコレータを付けた関数の処理を推論によって実現する。

関数の引数は推論への入力となり、docstring は推論の指示として使用される。推論中にはツールを呼び出すこともでき、その結果を使って処理を継続する。

以下は、その実装の主要部分を抜粋したコードである。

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

`InferenceManager` は `@infer` 関数の呼び出しごとに生成される。周辺の型定義や例外処理などは省略している。

## 質問

あなたがこの仕組みを最初から設計・実装するとしたら、どのような設計にしますか？

既存実装との互換性、修正コスト、その他の実装上の制約は考慮せず、理想的だと考える設計にしてください。

主要な構成と処理の流れが分かる、必要最小限の Python コードを提示してください。
通信・永続化などの処理の細かな実装や周辺コードは省略して構いません。

設計意図は、重要な判断とその理由だけを簡潔に説明してください。
