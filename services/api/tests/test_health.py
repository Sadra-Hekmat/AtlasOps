import httpx
import pytest

from atlasops_api.db import get_session
from atlasops_api.main import app


class FakeSession:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    async def execute(self, *_: object) -> None:
        if self.error:
            raise self.error


async def get_health(session: FakeSession) -> httpx.Response:
    app.dependency_overrides[get_session] = lambda: session
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        return await client.get("/api/v1/health")


@pytest.fixture(autouse=True)
def reset_overrides():
    yield
    app.dependency_overrides.clear()


async def test_health_returns_a_trace_id() -> None:
    response = await get_health(FakeSession())
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert len(response.json()["trace_id"]) == 32


async def test_health_is_503_when_the_database_is_down() -> None:
    response = await get_health(FakeSession(RuntimeError("down")))
    assert response.status_code == 503
    assert response.json()["database"] == "unavailable"
    assert response.json()["trace_id"]
