import json
import uuid

import httpx
import pytest

from app.main import app

ORDER_ID = str(uuid.uuid4())
BODY = {"customer_email": "a@example.com", "sku": "keyboard", "quantity": 1, "amount": 20}


class FakeExchange:
    def __init__(self) -> None:
        self.messages: list[dict] = []
        self.error: Exception | None = None

    async def publish(self, message, routing_key: str, timeout: float) -> None:
        if self.error:
            raise self.error
        self.messages.append(json.loads(message.body))


class Downstream:
    """Stands in for the orders and payments services."""

    def __init__(self) -> None:
        self.payment: httpx.Response | Exception = httpx.Response(200, json={"id": str(uuid.uuid4())})
        self.order_error: Exception | None = None
        self.status_update = 200
        self.statuses: list[str] = []
        self.exchange = FakeExchange()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/orders":
            if self.order_error:
                raise self.order_error
            return httpx.Response(201, json={"id": ORDER_ID})
        if request.url.path == f"/orders/{ORDER_ID}/status":
            self.statuses.append(json.loads(request.content)["status"])
            return httpx.Response(self.status_update, json={})
        if isinstance(self.payment, Exception):
            raise self.payment
        return self.payment


@pytest.fixture
async def downstream():
    fake = Downstream()
    app.state.http = httpx.AsyncClient(transport=httpx.MockTransport(fake))
    app.state.channel = type("Channel", (), {"default_exchange": fake.exchange})()
    yield fake
    await app.state.http.aclose()


async def checkout() -> httpx.Response:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/checkout", json=BODY)


async def test_success_marks_the_order_paid_and_notifies(downstream) -> None:
    response = await checkout()
    assert response.status_code == 200
    assert downstream.statuses == ["paid"]
    assert downstream.exchange.messages[0]["order_id"] == ORDER_ID


@pytest.mark.parametrize(
    ("payment", "expected_code", "expected_status"),
    [
        (httpx.Response(402, json={"detail": "declined"}), 402, "payment_declined"),
        (httpx.Response(500, text="not json"), 502, "payment_failed"),
        (httpx.ConnectError("refused"), 503, "payment_failed"),
    ],
)
async def test_payment_failures(downstream, payment, expected_code, expected_status) -> None:
    downstream.payment = payment
    response = await checkout()
    assert response.status_code == expected_code
    assert downstream.statuses == [expected_status]
    assert downstream.exchange.messages == []


async def test_orders_service_down_is_503(downstream) -> None:
    downstream.order_error = httpx.ConnectError("refused")
    assert (await checkout()).status_code == 503


async def test_paid_checkout_survives_queue_and_status_failures(downstream) -> None:
    downstream.status_update = 500
    downstream.exchange.error = RuntimeError("queue down")
    assert (await checkout()).status_code == 200
