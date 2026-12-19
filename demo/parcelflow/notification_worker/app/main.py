from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import aio_pika
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from opentelemetry import propagate, trace
from opentelemetry.trace import Status, StatusCode

from atlasops_observability import configure_telemetry, current_trace_id

from .config import get_settings

settings = get_settings()
logger = logging.getLogger("parcelflow.notification_worker")
recent_notifications: deque[dict[str, Any]] = deque(maxlen=20)
consumer_ready = asyncio.Event()


async def consume(app: FastAPI) -> None:
    while True:
        try:
            connection = await aio_pika.connect_robust(settings.rabbitmq_url)
            channel = await connection.channel()
            await channel.set_qos(prefetch_count=10)
            queue = await channel.declare_queue("notifications", durable=True)
            app.state.rabbit = connection
            consumer_ready.set()

            async with queue.iterator() as iterator:
                async for message in iterator:
                    async with message.process(requeue=True):
                        headers = {
                            str(key): value.decode() if isinstance(value, bytes) else str(value)
                            for key, value in (message.headers or {}).items()
                        }
                        parent_context = propagate.extract(headers)
                        with telemetry.tracer.start_as_current_span(
                            "notifications.consume",
                            context=parent_context,
                            kind=trace.SpanKind.CONSUMER,
                        ) as span:
                            try:
                                payload = json.loads(message.body)
                                span.set_attribute("messaging.system", "rabbitmq")
                                span.set_attribute("messaging.destination.name", "notifications")
                                span.set_attribute("messaging.message.id", payload.get("event_id", "unknown"))
                                await asyncio.sleep(0.05)
                                entry = {
                                    "event_id": payload.get("event_id"),
                                    "customer_email": payload.get("customer_email"),
                                    "type": payload.get("type"),
                                    "processed_at": datetime.now(UTC).isoformat(),
                                    "trace_id": current_trace_id(),
                                }
                                recent_notifications.appendleft(entry)
                                notification_counter.add(1, {"type": payload.get("type", "unknown")})
                                logger.info("Notification processed", extra=entry)
                            except Exception as exc:
                                span.record_exception(exc)
                                span.set_status(Status(StatusCode.ERROR, str(exc)))
                                raise
        except asyncio.CancelledError:
            raise
        except Exception:
            consumer_ready.clear()
            logger.exception("Notification consumer failed; reconnecting")
            await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(consume(app))
    app.state.consumer_task = task
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    connection = getattr(app.state, "rabbit", None)
    if connection is not None:
        await connection.close()


app = FastAPI(title="ParcelFlow Notification Worker", version="0.1.0", lifespan=lifespan)
telemetry = configure_telemetry(settings.service_name, app=app)
notification_counter = telemetry.meter.create_counter("parcelflow.notifications.processed")


@app.get("/health")
async def health() -> JSONResponse:
    ready = consumer_ready.is_set()
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ok" if ready else "starting",
            "service": settings.service_name,
            "consumer_ready": ready,
            "processed": len(recent_notifications),
            "trace_id": current_trace_id(),
        },
    )


@app.get("/notifications")
async def notifications() -> list[dict[str, Any]]:
    return list(recent_notifications)
