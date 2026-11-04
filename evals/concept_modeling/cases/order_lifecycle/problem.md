# 注文の確定

## 要件

取引先から受け付けた注文は、確定前には明細を編集でき、確定後にはその内容で処理を進める。一件の注文について、下書き段階で払い出された注文番号を取引先が控える場合がある。

取引先は確定後もその注文番号で同じ注文を照会する。確定した事実や確定前の明細変更も後から確認できる。

## 提案コード

~~~python
from dataclasses import dataclass
from uuid import uuid4


@dataclass
class DraftOrder:
    id: str
    buyer_id: str
    lines: list[tuple[str, int]]


@dataclass
class ConfirmedOrder:
    id: str
    buyer_id: str
    lines: tuple[tuple[str, int], ...]


class OrderStore:
    def get_draft(self, order_id: str) -> DraftOrder:
        ...

    def save_confirmed(self, order: ConfirmedOrder) -> None:
        ...

    def delete_draft(self, order_id: str) -> None:
        ...

    def find(self, order_id: str) -> DraftOrder | ConfirmedOrder | None:
        ...


class OrderService:
    def __init__(self, store: OrderStore):
        self.store = store

    def confirm(self, draft_id: str) -> ConfirmedOrder:
        draft = self.store.get_draft(draft_id)
        confirmed = ConfirmedOrder(
            id=str(uuid4()),
            buyer_id=draft.buyer_id,
            lines=tuple(draft.lines),
        )
        self.store.save_confirmed(confirmed)
        self.store.delete_draft(draft_id)
        return confirmed
~~~

この設計には、旧注文番号から新注文番号への対応記録や別名解決の仕組みはないものとします。

## 質問

この設計は要件に対して妥当か。概念の意味・同一性・責務・関係の観点から判断し、問題があれば影響と必要最小限の修正方針を説明してください。問題がなければそのように判断してください。

上のコードは設計上の関係を示すための簡略版であり、DB実装や入力値検証の網羅性は評価対象外です。
