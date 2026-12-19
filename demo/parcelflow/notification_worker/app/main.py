from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

import aio_pika
import httpx
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from opentelemetry import propagate, trace

from atlasops_observability import configure_telemetry, current_trace_id

from .config import get_settings

settings = get_settings()
logger = logging.getLogger("parcelflow.notification_worker")
recent_notifications: deque[dict[str, Any]] = deque(maxlen=20)
consumer_ready = asyncio.Event()
processed_total = 0

QUEUE = "notifications"
DEAD_LETTER_QUEUE = "notifications.dead"


async def look_up_order(order_id: Any) -> None:
    """Best effort: a failed lookup must not stop the notification."""

    try:
        async with httpx.AsyncClient(base_url=settings.order_lookup_url, timeout=2) as client:
            (await client.get(f"/orders/{order_id}")).raise_for_status()
    except httpx.HTTPError:
        logger.warning("Could not look up order %s", order_id, exc_info=True)


async def process_notification(message: AbstractIncomingMessage) -> None:
    headers = {
        str(key): value.decode() if isinstance(value, bytes) else str(value)
        for key, value in (message.headers or {}).items()
    }
    with telemetry.tracer.start_as_current_span(
        "notifications.consume",
        context=propagate.extract(headers),
        kind=trace.SpanKind.CONSUMER,
    ) as span:
        span.set_attribute("messaging.system", "rabbitmq")
        span.set_attribute("messaging.destination.name", QUEUE)
        payload = json.loads(message.body)
        if not isinstance(payload, dict):
            raise ValueError("Notification payload must be a JSON object")
        event_id = payload.get("event_id")
        event_type = payload.get("type", "unknown")
        span.set_attribute("messaging.message.id", str(event_id))
        if settings.order_lookup_url:
            await look_up_order(payload.get("order_id"))
        await asyncio.sleep(0.05)
        recent_notifications.appendleft(
            {
                "event_id": event_id,
                "customer_email": payload.get("customer_email"),
                "type": event_type,
                "processed_at": datetime.now(UTC).isoformat(),
                "trace_id": current_trace_id(),
            }
        )
        notification_counter.add(1, {"type": str(event_type)})
        logger.info("Notification processed", extra={"event_id": event_id})


async def handle_message(message: AbstractIncomingMessage, channel: AbstractChannel) -> None:
    """Process one message, parking it on the dead-letter queue if it cannot be processed.

    Requeueing a malformed message would redeliver it forever and block every
    message behind it.
    """

    global processed_total
    # If parking the message fails too, process() returns it to the queue.
    async with message.process(requeue=True):
        try:
            await process_notification(message)
            processed_total += 1
        except Exception as exc:
            logger.exception("Moving unprocessable message to %s", DEAD_LETTER_QUEUE)
            await channel.default_exchange.publish(
                aio_pika.Message(
                    body=message.body,
                    content_type=message.content_type,
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    headers={**(message.headers or {}), "x-error": repr(exc)[:500]},
                ),
                routing_key=DEAD_LETTER_QUEUE,
            )
            dead_letter_counter.add(1)


async def consume() -> None:
    while True:
        try:
            connection = await aio_pika.connect_robust(settings.rabbitmq_url)
            async with connection:
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=10)
                await channel.declare_queue(DEAD_LETTER_QUEUE, durable=True)
                queue = await channel.declare_queue(QUEUE, durable=True)
                consumer_ready.set()
                async with queue.iterator() as iterator:
                    async for message in iterator:
                        await handle_message(message, channel)
        except Exception:
            logger.exception("Notification consumer failed; reconnecting")
        finally:
            consumer_ready.clear()
        await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(consume())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(title="ParcelFlow Notification Worker", version="0.1.0", lifespan=lifespan)
telemetry = configure_telemetry(settings.service_name, app=app)
notification_counter = telemetry.meter.create_counter("parcelflow.notifications.processed")
dead_letter_counter = telemetry.meter.create_counter("parcelflow.notifications.dead_lettered")


@app.get("/health")
async def health() -> JSONResponse:
    ready = consumer_ready.is_set()
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ok" if ready else "starting",
            "service": settings.service_name,
            "consumer_ready": ready,
            "processed": processed_total,
            "trace_id": current_trace_id(),
        },
    )


@app.get("/notifications")
async def notifications() -> list[dict[str, Any]]:
    return list(recent_notifications)
