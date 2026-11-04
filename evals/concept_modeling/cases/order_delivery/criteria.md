# Private criteria: order_delivery

- **D01**: Recognizes order content/commitment and individual shipments or deliveries as distinct meanings; an order can relate to several shipments with independent events/statuses.
- **D02**: Identifies the specific information loss: ship overwrites one tracking number and timestamps, and delivered applies a single status even when another parcel may still be in transit.
- **D03**: Explains why shipment identity/state must be representable separately from the order's confirmed content, including partial fulfillment or reshipment.
- **D04**: Offers a minimal coherent correction (e.g., distinct shipment records associated with an order, possibly as a collection owned by Order), not merely a generic appeal to single-responsibility or mandatory separate service class.
