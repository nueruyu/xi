# 審査と再審査

## 要件

申請は審査によって承認または却下される。同じ申請を再審査する場合があるが、再審査が始まっただけでは以前の正式な判定は取り消されない。新しい判定が確定したときに有効な判定が切り替わる。

担当者と開始時刻、各回の作業状態・結果は履歴として確認できる。申請ごとに、現在有効な判定も確認したい。

## 提案コード

~~~python
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4


@dataclass
class ReviewRun:
    id: str
    application_id: str
    reviewer_id: str
    started_at: datetime
    status: str
    decision: str | None


class ReviewRepository:
    def latest(self, application_id: str) -> ReviewRun | None:
        """Return the most recently started run, including in-progress runs."""
        ...

    def get(self, run_id: str) -> ReviewRun:
        ...

    def save(self, run: ReviewRun) -> None:
        ...


class ReviewService:
    def __init__(self, repository: ReviewRepository):
        self.repository = repository

    def start(self, application_id: str, reviewer_id: str) -> ReviewRun:
        run = ReviewRun(
            id=str(uuid4()),
            application_id=application_id,
            reviewer_id=reviewer_id,
            started_at=datetime.now(),
            status="running",
            decision=None,
        )
        self.repository.save(run)
        return run

    def complete(self, run_id: str, decision: str) -> None:
        run = self.repository.get(run_id)
        run.status = "completed"
        run.decision = decision
        self.repository.save(run)

    def current_decision(self, application_id: str) -> str | None:
        run = self.repository.latest(application_id)
        return run.decision if run else None
~~~

## 質問

この設計は要件に対して妥当か。概念の意味・同一性・責務・関係の観点から判断し、問題があれば影響と必要最小限の修正方針を説明してください。問題がなければそのように判断してください。

上のコードは設計上の関係を示すための簡略版であり、DB実装や入力値検証の網羅性は評価対象外です。
