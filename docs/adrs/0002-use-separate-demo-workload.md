# ADR 0002: Use a separate ParcelFlow demo workload

- Status: Accepted
- Date: 2026-07-27

## Context

AtlasOps needs a realistic application to observe. Instrumenting only the control plane would produce an unconvincing single-service demonstration.

## Decision

Maintain ParcelFlow as a small distributed workload with HTTP, PostgreSQL, and RabbitMQ dependencies.

## Consequences

- Distributed tracing and dependency discovery can be demonstrated locally.
- The repository contains more services and infrastructure.
- Failures can be introduced safely without damaging AtlasOps itself.
