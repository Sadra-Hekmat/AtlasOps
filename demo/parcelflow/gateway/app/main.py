from __future__ import annotations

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
            import asyncio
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


@app.post("/checkout", response_model=CheckoutResponse)
async def checkout(request: CheckoutRequest) -> CheckoutResponse:
    checkout_id = uuid.uuid4()
    with telemetry.tracer.start_as_current_span("checkout.orchestration") as span:
        span.set_attribute("checkout.id", str(checkout_id))
        span.set_attribute("order.sku", request.sku)
        span.set_attribute("order.quantity", request.quantity)

        order_response = await app.state.http.post(
            f"{settings.orders_api_url}/orders",
            json={
                "checkout_id": str(checkout_id),
                "customer_email": request.customer_email,
                "sku": request.sku,
                "quantity": request.quantity,
                "amount": request.amount,
            },
        )
        if order_response.is_error:
            span.set_status(Status(StatusCode.ERROR, "Order creation failed"))
            raise HTTPException(status_code=502, detail="Orders service rejected the request")
        order = order_response.json()

        payment_response = await app.state.http.post(
            f"{settings.payments_api_url}/payments/authorize",
            json={"order_id": order["id"], "amount": request.amount},
        )
        payment = payment_response.json()
        if payment_response.is_error:
            span.set_status(Status(StatusCode.ERROR, payment.get("detail", "Payment failed")))
            checkout_counter.add(1, {"status": "payment_failed"})
            raise HTTPException(status_code=402, detail=payment.get("detail", "Payment authorization failed"))

        carrier: dict[str, str] = {}
        propagate.inject(carrier)
        notification = {
            "event_id": str(uuid.uuid4()),
            "type": "checkout.completed",
            "checkout_id": str(checkout_id),
            "order_id": order["id"],
            "customer_email": request.customer_email,
            "trace_context": carrier,
        }
        with telemetry.tracer.start_as_current_span("notifications.publish", kind=trace.SpanKind.PRODUCER) as publish_span:
            publish_span.set_attribute("messaging.system", "rabbitmq")
            publish_span.set_attribute("messaging.destination.name", "notifications")
            await app.state.channel.default_exchange.publish(
                aio_pika.Message(
                    body=json.dumps(notification).encode(),
                    content_type="application/json",
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    headers=carrier,
                ),
                routing_key="notifications",
            )

        checkout_counter.add(1, {"status": "completed"})
        logger.info("Checkout completed", extra={"checkout_id": str(checkout_id)})
        return CheckoutResponse(
            checkout_id=checkout_id,
            order_id=uuid.UUID(order["id"]),
            payment_id=uuid.UUID(payment["id"]),
            status="completed",
            trace_id=current_trace_id(),
        )
