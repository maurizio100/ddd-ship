# Events between the Harbors: outbox and inbox

How ship-backend sends its events to Kafka and takes in the events of other Harbors. The decisions
behind it are [ADR-0002](../../adr/0002-transactional-outbox-via-debezium.md) (outbox via Debezium) and
[ADR-0004](../../adr/0004-consume-kafka-events-in-ship-backend-through-an-idempotent-inbox.md)
(idempotent inbox). The table and column rules are in
[`guidelines/persistence.md`](guidelines/persistence.md); the listener rules in
[`guidelines/architecture.md`](guidelines/architecture.md). Pictured step by step in
[`outbox-and-inbox.flow.json`](outbox-and-inbox.flow.json).

## Sending: the transactional outbox

- The domain service writes the outbox row to `shipping_outbox` in the same transaction as the state change it publishes. Both commit together or not at all: a rolled-back change leaves no outbox row, and nothing is published.
- ship-backend never publishes to Kafka itself. It does not need Kafka to make a change.
- Each outbox row carries a `message_id` (the event id), an `aggregate_type`, an `aggregate_id`, an `event_type` and the JSON `payload`.
- Outbox rows are never deleted by ship-backend.
- Each Harbor has its own Debezium connector (`kafka-connect/connectors/shipping-outbox-<harbor>.json`) on its own database. It reads the new row from the write-ahead log through its replication slot, and its publication covers `shipping_outbox` only.
- The connector's EventRouter publishes the row to the topic `hexagonship-<aggregate_type>`, keyed by `aggregate_id`, with the payload as the record value and the `message_id` in the `id` header and the `event_type` in the `eventType` header.
- While Kafka Connect or Kafka is down, new rows wait in `shipping_outbox`. The replication slot keeps the connector's position, so the connector publishes them when it runs again.
- Debezium delivers at least once: after a restart it may publish a row again, under the same `message_id`.

## Receiving: the idempotent inbox

- Every Harbor consumes the topics `hexagonship-shipping`, `hexagonship-harbor` and `hexagonship-coast-guard`, in its own consumer group `ship-backend-<Harbor Name>`, its own events included.
- The Kafka listener reads the `id` and `eventType` headers, maps the payload onto its own inbound copy and hands it with the event id to a domain service. A listener ignores an event type it does not handle.
- The domain service first records the event id in the inbox (`inbox_events`), in the same transaction as the change the event causes. When the event id is already in the inbox, the event was already consumed and the service returns without any effect.
- A record that cannot be read is retried and then skipped, which loses the event. So a listener maps a field that is missing or unknown onto a documented default instead of failing.
