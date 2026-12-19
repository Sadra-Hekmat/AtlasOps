import uuid

import httpx
import pytest

from app.main import Order, app, get_session


class FakeSession:
    def __init__(self, order: Order | None) -> None:
        self.order = order
        self.commits = 0

    async def get(self, _model: type, _key: uuid.UUID) -> Order | None:
        return self.order

    async def commit(self) -> None:
        self.commits += 1


@pytest.fixture(autouse=True)
def reset_overrides():
    yield
    app.dependency_overrides.clear()


async def patch_status(session: FakeSession, status: str) -> httpx.Response:
    app.dependency_overrides[get_session] = lambda: session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        return await client.patch(f"/orders/{uuid.uuid4()}/status", json={"status": status})


def make_order() -> Order:
    from datetime import UTC, datetime

    return Order(
        id=uuid.uuid4(), checkout_id=uuid.uuid4(), customer_email="a@example.com", sku="keyboard",
        quantity=1, amount=20.0, status="created", created_at=datetime.now(UTC),
    )


async def test_status_is_updated_and_committed() -> None:
    session = FakeSession(make_order())
    response = await patch_status(session, "paid")
    assert response.status_code == 200
    assert response.json()["status"] == "paid"
    assert session.commits == 1


async def test_unknown_status_is_rejected() -> None:
    assert (await patch_status(FakeSession(make_order()), "banana")).status_code == 422


async def test_missing_order_is_404() -> None:
    assert (await patch_status(FakeSession(None), "paid")).status_code == 404
