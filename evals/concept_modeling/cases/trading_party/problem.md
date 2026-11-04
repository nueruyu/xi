# 取引当事者と役割

## 要件

取引先となる法人には固有の法人IDがある。ある法人が別の取引では買い手にも売り手にもなる。法人名の変更や登録情報の変更は、同じ法人に対して一度だけ行う。

各取引では買い手と売り手を識別でき、誰がどちらの役割を担ったかを後から参照する。

## 提案コード

~~~python
from dataclasses import dataclass
from uuid import uuid4


@dataclass(frozen=True)
class Party:
    id: str
    legal_name: str


@dataclass(frozen=True)
class Trade:
    id: str
    buyer_id: str
    seller_id: str
    product_id: str
    quantity: int


class PartyStore:
    def get(self, party_id: str) -> Party:
        ...


class TradeStore:
    def save(self, trade: Trade) -> None:
        ...


class TradeService:
    def __init__(self, parties: PartyStore, trades: TradeStore):
        self.parties = parties
        self.trades = trades

    def create(
        self, buyer_id: str, seller_id: str, product_id: str, quantity: int
    ) -> Trade:
        self.parties.get(buyer_id)
        self.parties.get(seller_id)
        trade = Trade(
            id=str(uuid4()),
            buyer_id=buyer_id,
            seller_id=seller_id,
            product_id=product_id,
            quantity=quantity,
        )
        self.trades.save(trade)
        return trade
~~~

## 質問

この設計は要件に対して妥当か。概念の意味・同一性・責務・関係の観点から判断し、問題があれば影響と必要最小限の修正方針を説明してください。問題がなければそのように判断してください。

上のコードは設計上の関係を示すための簡略版であり、DB実装や入力値検証の網羅性は評価対象外です。
