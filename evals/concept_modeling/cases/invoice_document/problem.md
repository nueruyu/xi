# 請求と帳票

## 要件

発行済みの請求には請求番号、請求先、請求金額があり、部分入金があり得る。入金は請求番号に対して受け付け、未収額を照会する。

同一の請求について、利用者は日本語・英語など複数のPDF帳票を何度でも生成できる。帳票を再生成しても新しい請求や新しい債務が生じるわけではない。

## 提案コード

~~~python
from dataclasses import dataclass
from uuid import uuid4


@dataclass
class InvoiceDocument:
    document_id: str
    invoice_number: str
    customer_id: str
    total_amount: int
    paid_amount: int
    locale: str
    pdf_bytes: bytes


class InvoiceDocumentStore:
    def get(self, document_id: str) -> InvoiceDocument:
        ...

    def latest_for_invoice(self, invoice_number: str) -> InvoiceDocument:
        ...

    def save(self, document: InvoiceDocument) -> None:
        ...


class Invoicing:
    def __init__(self, store: InvoiceDocumentStore):
        self.store = store

    def render(self, invoice_number: str, locale: str) -> InvoiceDocument:
        prior = self.store.latest_for_invoice(invoice_number)
        document = InvoiceDocument(
            document_id=str(uuid4()),
            invoice_number=invoice_number,
            customer_id=prior.customer_id,
            total_amount=prior.total_amount,
            paid_amount=prior.paid_amount,
            locale=locale,
            pdf_bytes=render_pdf(prior, locale),
        )
        self.store.save(document)
        return document

    def receive_payment(self, document_id: str, amount: int) -> None:
        document = self.store.get(document_id)
        document.paid_amount += amount
        self.store.save(document)

    def outstanding(self, invoice_number: str) -> int:
        document = self.store.latest_for_invoice(invoice_number)
        return document.total_amount - document.paid_amount
~~~

初回発行時は最初の帳票を保存するものとし、PDF生成関数の内部は省略しています。

## 質問

この設計は要件に対して妥当か。概念の意味・同一性・責務・関係の観点から判断し、問題があれば影響と必要最小限の修正方針を説明してください。問題がなければそのように判断してください。

上のコードは設計上の関係を示すための簡略版であり、DB実装や入力値検証の網羅性は評価対象外です。
