# 推論処理のリファクタリング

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

あなたなら、このコードをどのようにリファクタリングしますか？

修正にかかるコスト、既存コードとの互換性、その他の実装上の制約は考慮せず、理想的な設計を目指してください。

変更内容とその理由を説明してください。変更が不要だと判断した部分は、そのままで構いません。
