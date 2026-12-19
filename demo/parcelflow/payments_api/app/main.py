from __future__ import annotations

import asyncio
import logging
import random
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException
from opentelemetry.trace import Status, StatusCode
from pydantic import BaseModel, Field

from atlasops_observability import configure_telemetry, current_trace_id

from .config import get_settings

settings = get_settings()
logger = logging.getLogger("parcelflow.payments")
app = FastAPI(title="ParcelFlow Payments API", version="0.1.0")
telemetry = configure_telemetry(settings.service_name, app=app)
payment_counter = telemetry.meter.create_counter("parcelflow.payment_authorizations")
payment_latency = telemetry.meter.create_histogram("parcelflow.payment_latency_ms", unit="ms")


class AuthorizationRequest(BaseModel):
    order_id: uuid.UUID
    amount: float = Field(gt=0, le=100_000)


class AuthorizationResponse(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    amount: float
    status: str
    authorized_at: datetime
    trace_id: str | None


@app.get("/health")
async def health() -> dict[str, str | float | None]:
    return {
        "status": "ok",
        "service": settings.service_name,
        "failure_rate": settings.payment_failure_rate,
        "trace_id": current_trace_id(),
    }


@app.post("/payments/authorize", response_model=AuthorizationResponse)
async def authorize(payload: AuthorizationRequest) -> AuthorizationResponse:
    latency_ms = random.randint(settings.payment_min_latency_ms, settings.payment_max_latency_ms)
    with telemetry.tracer.start_as_current_span("payment.provider.authorize") as span:
        span.set_attribute("payment.amount", payload.amount)
        span.set_attribute("payment.order_id", str(payload.order_id))
        span.set_attribute("payment.simulated_latency_ms", latency_ms)
        await asyncio.sleep(latency_ms / 1000)
        payment_latency.record(latency_ms)

        if random.random() < settings.payment_failure_rate:
            payment_counter.add(1, {"status": "declined"})
            span.set_attribute("payment.status", "declined")
            span.set_status(Status(StatusCode.ERROR, "Simulated provider decline"))
            logger.warning("Payment declined", extra={"order_id": str(payload.order_id)})
            raise HTTPException(status_code=402, detail="Payment provider declined the authorization")

        payment_id = uuid.uuid4()
        payment_counter.add(1, {"status": "authorized"})
        span.set_attribute("payment.status", "authorized")
        logger.info("Payment authorized", extra={"payment_id": str(payment_id)})
        return AuthorizationResponse(
            id=payment_id,
            order_id=payload.order_id,
            amount=payload.amount,
            status="authorized",
            authorized_at=datetime.now(UTC),
            trace_id=current_trace_id(),
        )
