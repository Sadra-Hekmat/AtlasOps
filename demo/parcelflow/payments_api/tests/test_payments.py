import uuid

import httpx
import pytest

from app.main import app, settings


@pytest.mark.parametrize(("failure_rate", "expected"), [(0.0, 200), (1.0, 402)])
async def test_failure_rate_controls_the_outcome(monkeypatch, failure_rate: float, expected: int) -> None:
    monkeypatch.setattr(settings, "payment_failure_rate", failure_rate)
    monkeypatch.setattr(settings, "payment_min_latency_ms", 0)
    monkeypatch.setattr(settings, "payment_max_latency_ms", 0)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/payments/authorize", json={"order_id": str(uuid.uuid4()), "amount": 5})
    assert response.status_code == expected
