# Phase 1 architecture decisions

## Goal

Create a small but genuine distributed application whose runtime signals can be consumed by later AtlasOps topology, deployment, and incident features.

## Boundaries

- AtlasOps API owns control-plane metadata.
- ParcelFlow is a separate demo workload.
- Telemetry is exported through OTLP rather than directly to Grafana components.
- The notification queue demonstrates asynchronous context propagation.
- Production-grade identity, authorization, secrets, and multi-tenancy are deferred.

## Runtime flow

1. The gateway receives a checkout.
2. It creates an order over HTTP.
3. It authorizes payment over HTTP.
4. It publishes a completion event to RabbitMQ.
5. The worker consumes and processes that event.
6. All participating services export telemetry to the collector.

## Future discovery inputs

Phase 2 can infer runtime dependencies from spans while comparing them with the declared records seeded in the AtlasOps database.
