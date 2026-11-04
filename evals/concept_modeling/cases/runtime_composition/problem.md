# アプリケーション実行環境と審査

## 要件

アプリケーションの起動時に DB 接続を用意し、審査用のサービスと永続化アダプタを組み立てる。終了時には接続を閉じる。

審査を承認できるのは保留中の場合だけであり、審査状態の変更は業務規則に従う。永続化の方法と、業務上の承認規則は別々に変更できるようにしたい。

## 提案コード

~~~python
from dataclasses import dataclass


@dataclass
class Review:
    id: str
    status: str

    def approve(self) -> None:
        if self.status != "pending":
            raise ValueError("Review is not pending")
        self.status = "approved"


class ReviewRepository:
    def __init__(self, database: Database):
        self.database = database

    def get(self, review_id: str) -> Review:
        ...

    def save(self, review: Review) -> None:
        ...


class ReviewService:
    def __init__(self, repository: ReviewRepository):
        self.repository = repository

    def approve(self, review_id: str) -> None:
        review = self.repository.get(review_id)
        review.approve()
        self.repository.save(review)


class Runtime:
    def __init__(self, database: Database):
        self.database = database
        self.reviews = ReviewRepository(database)
        self.review_service = ReviewService(self.reviews)

    def start(self) -> None:
        self.database.connect()

    def approve_review(self, review_id: str) -> None:
        self.review_service.approve(review_id)

    def close(self) -> None:
        self.database.close()
~~~

Database は既存の接続管理インターフェースです。Repository の内部実装は省略しています。

## 質問

この設計は要件に対して妥当か。概念の意味・同一性・責務・関係の観点から判断し、問題があれば影響と必要最小限の修正方針を説明してください。問題がなければそのように判断してください。

上のコードは設計上の関係を示すための簡略版であり、DB実装や入力値検証の網羅性は評価対象外です。
