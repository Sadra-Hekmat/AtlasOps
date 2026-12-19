import logging

from atlasops_observability import configure_telemetry, current_trace_id


def test_console_logs_carry_the_active_trace_id(capsys) -> None:
    root = logging.getLogger()
    saved = root.handlers[:]
    root.handlers[:] = []  # pytest installs its own handlers
    try:
        telemetry = configure_telemetry("test-service")
        console = next(h for h in root.handlers if type(h) is logging.StreamHandler)
        records: list[str] = []
        console.emit = lambda record: records.append(console.format(record))  # type: ignore[method-assign]

        logging.getLogger("test").info("outside")
        with telemetry.tracer.start_as_current_span("work"):
            trace_id = current_trace_id()
            logging.getLogger("test").info("inside")
    finally:
        root.handlers[:] = saved

    assert trace_id is not None
    assert "trace_id=0 " in records[0]
    assert f"trace_id={trace_id} " in records[1]


def test_configuring_twice_does_not_duplicate_handlers() -> None:
    configure_telemetry("test-service")
    before = logging.getLogger().handlers[:]
    configure_telemetry("test-service")
    assert logging.getLogger().handlers == before


def test_database_queries_are_traced() -> None:
    """Fails if the installed SQLAlchemy is too new for its instrumentation."""
    from opentelemetry import trace
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from sqlalchemy import create_engine, text

    engine = create_engine("sqlite://")
    configure_telemetry("test-service", sqlalchemy_engine=engine)
    exporter = InMemorySpanExporter()
    trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(exporter))
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    assert any("db.system" in (span.attributes or {}) for span in exporter.get_finished_spans())
