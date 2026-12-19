# ADR 0001: Use OTLP as the telemetry boundary

- Status: Accepted
- Date: 2026-07-27

## Context

AtlasOps needs traces, metrics, and logs but should not force application code to depend on a single observability vendor.

## Decision

Every application exports OpenTelemetry Protocol data to an OpenTelemetry Collector. The collector handles routing to Tempo, Prometheus, Loki, Azure Monitor, or future backends.

## Consequences

- Application instrumentation remains portable.
- Collector configuration becomes an operational dependency.
- Backend replacements do not require modifying every service.
