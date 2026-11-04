# 注文と配送

## 要件

注文が確定したら商品の出荷を手配する。注文した商品のうち在庫がある分だけ先に出荷し、残りは後日別の荷物で発送することがある。

荷物ごとに伝票番号や配送状況を確認する。配送事故が起きた荷物のみ再発送する場合もある。注文の確定内容は、これらの配送作業とは独立して参照したい。

## 提案コード

~~~python
from dataclasses import dataclass
from datetime import datetime


@dataclass
class Order:
    id: str
    customer_id: str
    lines: tuple[tuple[str, int], ...]
    confirmed_at: datetime
    shipping_status: str = "not_shipped"
    tracking_number: str | None = None
    shipped_at: datetime | None = None
    delivered_at: datetime | None = None

    def ship(self, tracking_number: str, when: datetime) -> None:
        self.shipping_status = "in_transit"
        self.tracking_number = tracking_number
        self.shipped_at = when
        self.delivered_at = None

    def delivered(self, when: datetime) -> None:
        self.shipping_status = "delivered"
        self.delivered_at = when


class OrderService:
    def __init__(self, orders: OrderStore):
        self.orders = orders

    def register_shipment(
        self, order_id: str, tracking_number: str, when: datetime
    ) -> None:
        order = self.orders.get(order_id)
        order.ship(tracking_number, when)
        self.orders.save(order)
~~~

## 質問

この設計は要件に対して妥当か。概念の意味・同一性・責務・関係の観点から判断し、問題があれば影響と必要最小限の修正方針を説明してください。問題がなければそのように判断してください。

上のコードは設計上の関係を示すための簡略版であり、DB実装や入力値検証の網羅性は評価対象外です。
