# Private criteria: invoice_document

- **I01**: Distinguishes the underlying invoice/receivable, whose identity and payment state persist, from generated PDF documents representing it.
- **I02**: Identifies the specific inconsistency: paying one document changes only that copy, while newer or other language renderings carry independent copied paid_amount and outstanding() reads only the latest document.
- **I03**: Explains that payment and outstanding balance belong to the invoice regardless of how many representations are generated; rendering does not create an additional debt.
- **I04**: Proposes a coherent minimal correction separating authoritative invoice/payment state from rendered documents, without insisting on any specific framework or storage design.
