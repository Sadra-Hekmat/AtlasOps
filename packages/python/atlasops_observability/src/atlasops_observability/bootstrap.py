from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from typing import Any

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

_configured_services: set[str] = set()
_httpx_instrumented = False

_CONSOLE_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s trace_id=%(otelTraceID)s span_id=%(otelSpanID)s %(message)s"
)


@dataclass(frozen=True)
class Telemetry:
    tracer: trace.Tracer
    meter: metrics.Meter


def _is_insecure() -> bool:
    return os.getenv("OTEL_EXPORTER_OTLP_INSECURE", "true").lower() in {"1", "true", "yes"}


def _export_enabled(signal: str) -> bool:
    """Honor the standard OTEL_<SIGNAL>_EXPORTER=none switch (used by the tests)."""

    return os.getenv(f"OTEL_{signal}_EXPORTER", "otlp").strip().lower() != "none"


def current_trace_id() -> str | None:
    span_context = trace.get_current_span().get_span_context()
    if not span_context.is_valid:
        return None
    return format(span_context.trace_id, "032x")


def configure_telemetry(
    service_name: str,
    *,
    app: Any | None = None,
    sqlalchemy_engine: Any | None = None,
) -> Telemetry:
    """Configure traces, metrics, and logs once for a process.

    The helper intentionally keeps application code vendor-neutral. Everything is
    exported over OTLP to the collector selected by environment variables.
    """

    global _httpx_instrumented

    # Emit the stable HTTP metrics (http.server.request.duration, in seconds)
    # instead of the deprecated millisecond ones. Must be set before instrumenting.
    os.environ.setdefault("OTEL_SEMCONV_STABILITY_OPT_IN", "http")

    if service_name not in _configured_services:
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
        resource = Resource.create(
            {
                SERVICE_NAME: service_name,
                "deployment.environment.name": os.getenv("OTEL_ENVIRONMENT", "local"),
                "service.version": os.getenv("SERVICE_VERSION", "0.1.0"),
            }
        )

        tracer_provider = TracerProvider(resource=resource)
        if _export_enabled("TRACES"):
            tracer_provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=_is_insecure()))
            )
        trace.set_tracer_provider(tracer_provider)

        metric_readers = []
        if _export_enabled("METRICS"):
            metric_readers.append(
                PeriodicExportingMetricReader(
                    OTLPMetricExporter(endpoint=endpoint, insecure=_is_insecure()),
                    export_interval_millis=10_000,
                )
            )
        meter_provider = MeterProvider(resource=resource, metric_readers=metric_readers)
        metrics.set_meter_provider(meter_provider)

        logger_provider = LoggerProvider(resource=resource)
        if _export_enabled("LOGS"):
            logger_provider.add_log_record_processor(
                BatchLogRecordProcessor(OTLPLogExporter(endpoint=endpoint, insecure=_is_insecure()))
            )
        set_logger_provider(logger_provider)

        root_logger = logging.getLogger()
        root_logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))
        if not any(type(handler) is logging.StreamHandler for handler in root_logger.handlers):
            console = logging.StreamHandler()
            console.setFormatter(
                logging.Formatter(_CONSOLE_FORMAT, defaults={"otelTraceID": "0", "otelSpanID": "0"})
            )
            root_logger.addHandler(console)

        # Adds trace and span IDs to every record and installs the OTLP log handler.
        LoggingInstrumentor().instrument(set_logging_format=False, inject_trace_context=True)
        _configured_services.add(service_name)

    if not _httpx_instrumented:
        HTTPXClientInstrumentor().instrument()
        _httpx_instrumented = True

    if app is not None:
        FastAPIInstrumentor.instrument_app(app, excluded_urls="health,ready")

    if sqlalchemy_engine is not None:
        sync_engine = getattr(sqlalchemy_engine, "sync_engine", sqlalchemy_engine)
        SQLAlchemyInstrumentor().instrument(engine=sync_engine)

    return Telemetry(
        tracer=trace.get_tracer(service_name),
        meter=metrics.get_meter(service_name),
    )
