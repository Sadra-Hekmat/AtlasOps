# ADR 0003: Derive live topology from service-graph metrics

- Status: Accepted
- Date: 2026-12-19

## Context

AtlasOps must show which services really call each other and compare that with the declared architecture. The calls are recorded in distributed traces, but reading and aggregating raw traces on every request would be slow and would duplicate work the telemetry stack already does.

## Decision

Tempo's metrics generator turns traces into `traces_service_graph_*` metrics in Prometheus. The AtlasOps API queries those metrics for a time window and merges them with the declared dependencies in PostgreSQL. Nothing observed is stored.

- `services.telemetry_name` links a declared service to its name in traces. Databases are identified by database name.
- Traces connect a message producer directly to its consumer. When exactly one declared queue is linked to either of them, AtlasOps shows the traffic passing through that queue.
- Traffic is ignored when neither side is a declared service. This hides AtlasOps monitoring itself.
- Health comes from the error rate of incoming calls: degraded from 5%, failing from 20%.

## Consequences

- The map needs no extra storage or background worker, and it follows the selected time window exactly.
- A connection that is used rarely appears as "not seen" in short windows. It means "no recent traffic", not "unused".
- Only traced calls are visible. If instrumentation breaks, its connections silently become "not seen", so a unit test guards database tracing.
- History, such as "when did this connection first appear", would require storing observations later.
