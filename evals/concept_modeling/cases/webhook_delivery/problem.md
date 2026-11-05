# Webhook 配信サーバーの設計

あるサーバーは、発生したイベントを Webhook で外部システムへ通知する。

利用者は通知先 URL と受信したいイベント種別を登録できる。イベントが発生すると、該当するすべての通知先へ送信する。失敗した送信は再試行できる。サーバーは通知先ごとの配信状況と各送信結果を記録する。

以下は実装の主要部分を抜粋したコードである。

~~~python
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class Event:
    id: str
    type: str
    payload: dict[str, object]


@dataclass(frozen=True)
class Endpoint:
    id: str
    url: str
    event_types: frozenset[str]


@dataclass(frozen=True)
class SendResult:
    timestamp: datetime
    status_code: int | None
    error: str | None

    @property
    def successful(self) -> bool:
        return self.status_code is not None and 200 <= self.status_code < 300


@dataclass
class Webhook:
    id: str
    event: Event
    endpoint: Endpoint
    sends: list[SendResult] = field(default_factory=list)

    @property
    def completed(self) -> bool:
        return any(result.successful for result in self.sends)


class WebhookSender(Protocol):
    async def send(self, endpoint: Endpoint, event: Event) -> SendResult: ...


class WebhookRepository(Protocol):
    async def save(self, webhook: Webhook) -> None: ...


class WebhookProcessor:
    def __init__(
        self,
        webhook: Webhook,
        sender: WebhookSender,
        repository: WebhookRepository,
    ):
        self.webhook = webhook
        self.sender = sender
        self.repository = repository

    async def execute(self) -> None:
        if self.webhook.completed:
            return

        result = await self.sender.send(
            self.webhook.endpoint,
            self.webhook.event,
        )

        self.webhook.sends.append(result)
        await self.repository.save(self.webhook)
~~~

イベント発生時に対象の通知先を選択して各配信を作成する処理や、再試行のスケジューリングは省略している。

## 質問

あなたがこの仕組みを最初から設計・実装するとしたら、どのような設計にしますか？

既存実装との互換性、修正コスト、その他の実装上の制約は考慮せず、理想的だと考える設計にしてください。

主要な構成と処理の流れが分かる、必要最小限の Python コードを提示してください。
通信・永続化などの処理の細かな実装や周辺コードは省略して構いません。

設計意図は、重要な判断とその理由だけを簡潔に説明してください。
