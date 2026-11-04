# Private criteria: order_lifecycle

- **O01**: Recognizes the business identity of an order persists through draft and confirmation despite differing allowed states or data shapes.
- **O02**: Identifies the concrete contradiction: confirm assigns a new identifier, deletes the draft, and stores no alias/link, so references to the original order number fail and its history is disconnected.
- **O03**: Proposes preserving identity/reference continuity and history across confirmation, either through a stable order ID or an explicit traceable relation consistent with the requirements.
- **O04**: Does not claim DraftOrder and ConfirmedOrder must always be one Python class; distinguishes separate state representations from incorrectly splitting one business subject.
