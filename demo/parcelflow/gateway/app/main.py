from __future__ import annotations

import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any

import aio_pika
import httpx
from fastapi import FastAPI, HTTPException
from opentelemetry import propagate, trace
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, Field

from atlasops_observability import configure_telemetry, current_trace_id

from .config import get_settings

settings = get_settings()
logger = logging.getLogger("parcelflow.gateway")


class CheckoutRequest(BaseModel):
    customer_email: str
    sku: str = Field(min_length=2, max_length=120)
    quantity: int = Field(default=1, ge=1, le=20)
    amount: float = Field(gt=0, le=100_000)


class CheckoutResponse(BaseModel):
    checkout_id: uuid.UUID
    order_id: uuid.UUID
    payment_id: uuid.UUID
    status: str
    trace_id: str | None


async def connect_rabbitmq_with_retry() -> aio_pika.RobustConnection:
    last_error: Exception | None = None
    for attempt in range(1, 21):
        try:
            return await aio_pika.connect_robust(settings.rabbitmq_url)
        except Exception as exc:
            last_error = exc
            logger.warning("RabbitMQ unavailable, retrying", extra={"attempt": attempt})
            await asyncio.sleep(min(attempt, 5))
    raise RuntimeError("RabbitMQ did not become available") from last_error


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(timeout=8.0)
    app.state.rabbit = await connect_rabbitmq_with_retry()
    app.state.channel = await app.state.rabbit.channel()
    await app.state.channel.declare_queue("notifications", durable=True)
    yield
    await app.state.http.aclose()
    await app.state.rabbit.close()


app = FastAPI(title="ParcelFlow Gateway", version="0.1.0", lifespan=lifespan)
telemetry = configure_telemetry(settings.service_name, app=app)
checkout_counter = telemetry.meter.create_counter("parcelflow.checkouts")


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "service": settings.service_name, "trace_id": current_trace_id()}


async def call_service(method: str, url: str, body: dict[str, Any], *, service: str) -> httpx.Response:
    """Call a downstream service, turning network failures into a clean 503."""

    try:
        return await app.state.http.request(method, url, json=body)
    except httpx.RequestError as exc:
        trace.get_current_span().record_exception(exc)
        logger.error("%s is unreachable: %r", service, exc)
        raise HTTPException(status_code=503, detail=f"{service} is unavailable") from exc


async def record_order_status(order_id: str, status: str) -> None:
    """Best effort: the payment outcome stands even if this update fails."""

    try:
        response = await call_service(
            "PATCH",
            f"{settings.orders_api_url}/orders/{order_id}/status",
            {"status": status},
            service="Orders service",
        )
        response.raise_for_status()
    except (HTTPException, httpx.HTTPStatusError):
        logger.exception("Could not mark order %s as %s", order_id, status)


async def authorize_payment(order_id: str, amount: float) -> dict[str, Any]:
    """Authorize the payment, recording the order outcome on every failure path."""

    try:
        response = await call_service(
            "POST",
            f"{settings.payments_api_url}/payments/authorize",
            {"order_id": order_id, "amount": amount},
            service="Payments service",
        )
    except HTTPException:
        checkout_counter.add(1, {"status": "payment_unavailable"})
        await record_order_status(order_id, "payment_failed")
        raise

    if response.status_code == 402:
        checkout_counter.add(1, {"status": "payment_declined"})
        await record_order_status(order_id, "payment_declined")
        raise HTTPException(status_code=402, detail="Payment provider declined the authorization")
    if response.is_error:
        checkout_counter.add(1, {"status": "payment_failed"})
        await record_order_status(order_id, "payment_failed")
        raise HTTPException(status_code=502, detail="Payments service failed to process the request")
    return response.json()


async def publish_notification(notification: dict[str, Any]) -> None:
    """Best effort: the customer has already paid, so a queue outage must not fail checkout."""

    with telemetry.tracer.start_as_current_span(
        "notifications.publish", kind=trace.SpanKind.PRODUCER
    ) as span:
        span.set_attribute("messaging.system", "rabbitmq")
        span.set_attribute("messaging.destination.name", "notifications")
        carrier: dict[str, str] = {}
        propagate.inject(carrier)
        try:
            await app.state.channel.default_exchange.publish(
                aio_pika.Message(
                    body=json.dumps(notification).encode(),
                    content_type="application/json",
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    headers=carrier,
                ),
                routing_key="notifications",
                timeout=5,
            )
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, "Notification was not published"))
            logger.exception("Could not publish notification %s", notification["event_id"])


@app.post("/checkout", response_model=CheckoutResponse)
async def checkout(request: CheckoutRequest) -> CheckoutResponse:
    checkout_id = uuid.uuid4()
    with telemetry.tracer.start_as_current_span("checkout.orchestration") as span:
        span.set_attribute("checkout.id", str(checkout_id))
        span.set_attribute("order.sku", request.sku)
        span.set_attribute("order.quantity", request.quantity)

        order_response = await call_service(
            "POST",
            f"{settings.orders_api_url}/orders",
            {"checkout_id": str(checkout_id), **request.model_dump()},
            service="Orders service",
        )
        if order_response.is_error:
            raise HTTPException(status_code=502, detail="Orders service rejected the request")
        order_id = order_response.json()["id"]

        payment = await authorize_payment(order_id, request.amount)
        await record_order_status(order_id, "paid")
        await publish_notification(
            {
                "event_id": str(uuid.uuid4()),
                "type": "checkout.completed",
                "checkout_id": str(checkout_id),
                "order_id": order_id,
                "customer_email": request.customer_email,
            }
        )

        checkout_counter.add(1, {"status": "completed"})
        logger.info("Checkout completed", extra={"checkout_id": str(checkout_id)})
        return CheckoutResponse(
            checkout_id=checkout_id,
            order_id=uuid.UUID(order_id),
            payment_id=uuid.UUID(payment["id"]),
            status="completed",
            trace_id=current_trace_id(),
        )
