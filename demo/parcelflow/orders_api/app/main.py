from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from opentelemetry.instrumentation.utils import suppress_instrumentation
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, Float, Integer, String, func, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from atlasops_observability import configure_telemetry, current_trace_id

from .config import get_settings

settings = get_settings()
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    checkout_id: Mapped[uuid.UUID] = mapped_column(index=True)
    customer_email: Mapped[str] = mapped_column(String(255))
    sku: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int] = mapped_column(Integer())
    amount: Mapped[float] = mapped_column(Float())
    status: Mapped[str] = mapped_column(String(32), default="created")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CreateOrder(BaseModel):
    checkout_id: uuid.UUID
    customer_email: str
    sku: str = Field(min_length=2, max_length=120)
    quantity: int = Field(ge=1, le=20)
    amount: float = Field(gt=0)


class UpdateOrderStatus(BaseModel):
    status: Literal["paid", "payment_declined", "payment_failed"]


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    checkout_id: uuid.UUID
    customer_email: str
    sku: str
    quantity: int
    amount: float
    status: str
    created_at: datetime


async def get_session():
    async with SessionFactory() as session:
        yield session


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title="ParcelFlow Orders API", version="0.1.0", lifespan=lifespan)
telemetry = configure_telemetry(settings.service_name, app=app, sqlalchemy_engine=engine)
order_counter = telemetry.meter.create_counter("parcelflow.orders.created")


@app.get("/health")
async def health(session: AsyncSession = Depends(get_session)) -> dict[str, str | None]:
    # Health probes are not customer traffic, so keep them off the live topology.
    with suppress_instrumentation():
        await session.execute(text("SELECT 1"))
    return {"status": "ok", "service": settings.service_name, "trace_id": current_trace_id()}


@app.post("/orders", response_model=OrderResponse, status_code=201)
async def create_order(payload: CreateOrder, session: AsyncSession = Depends(get_session)) -> Order:
    order = Order(**payload.model_dump())
    session.add(order)
    await session.commit()
    await session.refresh(order)
    # No SKU label: it is free text from the customer and would create one series per value.
    order_counter.add(1)
    return order


@app.patch("/orders/{order_id}/status", response_model=OrderResponse)
async def update_order_status(
    order_id: uuid.UUID, payload: UpdateOrderStatus, session: AsyncSession = Depends(get_session)
) -> Order:
    order = await session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    order.status = payload.status
    await session.commit()
    return order


@app.get("/orders/{order_id}", response_model=OrderResponse)
async def get_order(order_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> Order:
    order = await session.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return order
