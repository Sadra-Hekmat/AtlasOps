import json
from contextlib import asynccontextmanager

import pytest

from app import main


class FakeMessage:
    content_type = "application/json"

    def __init__(self, body: bytes) -> None:
        self.body = body
        self.headers = {"traceparent": "00-" + "a" * 32 + "-" + "b" * 16 + "-01"}
        self.acked = False

    @asynccontextmanager
    async def process(self, requeue: bool):
        yield
        self.acked = True


class FakeChannel:
    def __init__(self) -> None:
        self.default_exchange = self
        self.published: list[tuple[str, bytes]] = []

    async def publish(self, message, routing_key: str) -> None:
        self.published.append((routing_key, message.body))


@pytest.fixture(autouse=True)
def clear_state():
    main.recent_notifications.clear()


async def test_valid_message_is_processed_within_the_senders_trace() -> None:
    message, channel = FakeMessage(json.dumps({"event_id": "1", "type": "t"}).encode()), FakeChannel()
    await main.handle_message(message, channel)
    assert message.acked and channel.published == []
    assert main.recent_notifications[0]["trace_id"] == "a" * 32


@pytest.mark.parametrize("body", [b"not-json", b"[1, 2]"])
async def test_malformed_message_is_dead_lettered_not_requeued(body: bytes) -> None:
    message, channel = FakeMessage(body), FakeChannel()
    await main.handle_message(message, channel)
    assert message.acked
    assert channel.published == [("notifications.dead", body)]
    assert not main.recent_notifications


async def test_notification_survives_a_failed_order_lookup(monkeypatch) -> None:
    monkeypatch.setattr(main.settings, "order_lookup_url", "http://127.0.0.1:1")
    message, channel = FakeMessage(b'{"event_id": "1", "order_id": "2"}'), FakeChannel()
    await main.handle_message(message, channel)
    assert message.acked and channel.published == []
    assert len(main.recent_notifications) == 1
