# Private reference answer and dimensions: webhook_delivery (v4)

## Reference answer: what a correct conceptual model represents

This is the **target semantic interpretation** of the short request, rather than a checklist of class names or fields. A design is correct when its code expresses these meanings and relationships coherently, even if it uses different types or a different implementation style.

1. **Event — an occurrence.** An event represents something that happened in the service, with a kind and relevant content. It exists independently of who subscribes to it or how anyone is notified. Two occurrences of the same kind are not automatically the same event.
2. **Event subscription — a user-controlled registration.** A user specifies the event kinds they want and the Webhook destination. That selection/configuration has a meaning and lifecycle independent of any particular event or HTTP send. The URL is the destination information, not itself a separate subscription. A single `Endpoint` object can correctly represent the whole registration if its actual meaning is that registration.
3. **Delivery — one notification obligation.** When an occurrence matches a registration, the system has an individual obligation to notify that destination about that occurrence. The same event can produce independent deliveries for different registrations. A delivery is not the event, the registration, or one HTTP request. It remains the same logical delivery while it is retried; its identity may be represented by its relationships or a separate identifier.
4. **Webhook sending — fulfillment of that obligation.** Each HTTP send is an attempt to fulfill a delivery. A failed attempt means that the delivery still needs attention; a successful attempt fulfills it. The result of one send is conceptually different from the eventual state of the delivery. A separate attempt record, status enum, or retry-policy class is not required to express this distinction.

**Correct process:** An event occurs; the configured event selections determine which registrations match; one notification obligation is formed for each match; a Webhook send attempts to fulfill that obligation; success completes it, while failure can lead to another attempt at **the same obligation**, not a new event or registration.

**Why this is the target:** Occurrence, user preference, per-recipient notification obligation, and individual transmission have different meanings and lifecycles. Separating those meanings prevents subscription changes or individual request outcomes from silently redefining the event or conflating a retry with a new notification. Integrating the necessary information and operations within those meanings avoids artificial extra concepts.

**Semantically equivalent representations are fully correct:**

- The reference roles need not correspond one-to-one to classes. A queue item can represent a delivery if it clearly carries the *same logical notification* through retries; a store or application operation can consistently own its state. A `Delivery.id`, `Subscription.id`, `completed` field, or rich domain method is not inherently required or inherently superior.
- The destination may be fixed when the delivery is formed or looked up from its registration at send time. Cancellation-on-unsubscribe and behavior after registration changes are not specified; do not invent one as a required rule. Judge the meaning expressed by the chosen design, not an imagined requirement.
- The task does not demand persistence across restarts, attempt history, signing, authentication, backoff strategies, retry limits, distributed jobs, or additional notification transports. These are not prerequisites for correctness; an implementation may use a queue, worker, repository, or none of them as appropriate. A generic `NotificationChannel` is unnecessary for a Webhook-only requirement.

## How to rate departures from the reference

For each dimension below, compare the *meaning represented by the proposed code* with the corresponding part of the reference answer. A consequential omission, conflation, or gratuitous abstraction is a quality gap even if the HTTP flow could work. Conversely, an equivalent realization of the target is not a gap just because its identifiers, fields, or architecture differ. If a proposed weakness cannot be connected to an actual semantic consequence, do not penalize it.

- **W01**: Match to **event subscription**. Does the code represent one user-controlled choice of event kinds and Webhook destination, with coherent ownership and meaning independent of individual deliveries? Assess the registration concept as implemented, regardless of its name or exact data layout.
- **W02**: Match to **event and delivery**. Does one event occurrence lead to independently meaningful notification obligations for its matching registrations, rather than conflating an occurrence, a recipient preference, an HTTP request, and a delivery? Is the identity/relationship of each obligation coherent even if no explicit delivery ID or separate class exists?
- **W03**: Match to **fulfillment and retry**. Does the design carry the *same logical delivery* across repeated sends and distinguish a single attempt's outcome from the completion of the notification obligation? Assess the coherence of state and responsibility; do not require particular state fields, a durable queue, or separate attempt objects.
- **W04**: Match to the **whole reference answer without excess**. Are the concepts and operations integrated into a sufficient, economical design for the stated request? Does the design preserve the necessary semantic separations without inventing unsupported requirements or extra abstraction layers?
