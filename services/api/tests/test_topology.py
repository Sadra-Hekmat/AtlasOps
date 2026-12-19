import uuid

import httpx
import pytest

from atlasops_api.db import get_session
from atlasops_api.main import app
from atlasops_api.models import Service, ServiceDependency
from atlasops_api.topology import ObservedCall, build_topology, fetch_observed_calls

IDS = {name: uuid.uuid4() for name in ["gateway", "orders", "worker", "db", "queue"]}
KINDS = {"db": "database", "queue": "queue"}
SERVICES = [
    Service(
        id=service_id,
        name=name.title(),
        kind=KINDS.get(name, "service"),
        telemetry_name=None if name == "queue" else name,
    )
    for name, service_id in IDS.items()
]


def depends(source: str, target: str, protocol: str) -> ServiceDependency:
    return ServiceDependency(source_service_id=IDS[source], target_service_id=IDS[target], protocol=protocol)


DEPENDENCIES = [
    depends("gateway", "orders", "http"),
    depends("orders", "db", "postgres"),
    depends("gateway", "queue", "amqp"),
    depends("worker", "queue", "amqp"),
]


def build(*calls: ObservedCall):
    topology = build_topology(SERVICES, DEPENDENCIES, calls, window_minutes=5)
    names = {str(service_id): name for name, service_id in IDS.items()}
    edges = {(names.get(e.source, e.source), names.get(e.target, e.target)): e for e in topology.edges}
    nodes = {names.get(n.id, n.id): n for n in topology.nodes}
    return nodes, edges


def test_declared_edges_are_confirmed_only_by_traffic() -> None:
    _, edges = build(ObservedCall("gateway", "orders", requests=50, failures=5, p95_ms=120))
    edge = edges["gateway", "orders"]
    assert (edge.status, edge.requests_per_minute, edge.error_rate, edge.p95_ms) == ("confirmed", 10, 0.1, 120)
    assert edges["orders", "db"].status == "unobserved"


def test_undeclared_call_between_known_services_is_flagged() -> None:
    _, edges = build(ObservedCall("worker", "orders", requests=1))
    assert edges["worker", "orders"].status == "undeclared"
    assert edges["worker", "orders"].protocol == "http"


def test_unknown_target_becomes_an_undeclared_node() -> None:
    nodes, edges = build(ObservedCall("orders", "cache", "database", requests=1))
    assert nodes["observed:cache"].declared is False
    assert nodes["observed:cache"].kind == "database"
    assert edges["orders", "observed:cache"].status == "undeclared"


def test_messages_are_shown_through_the_declared_queue() -> None:
    nodes, edges = build(ObservedCall("gateway", "worker", "messaging_system", requests=5))
    assert edges["gateway", "queue"].status == edges["worker", "queue"].status == "confirmed"
    assert ("gateway", "worker") not in edges
    assert nodes["queue"].health == nodes["worker"].health == "healthy"


def test_external_traffic_sets_health_without_adding_a_node() -> None:
    nodes, edges = build(ObservedCall("user", "gateway", "virtual_node", requests=10, failures=10))
    assert nodes["gateway"].health == "failing"
    assert len(nodes) == len(IDS) and len(edges) == len(DEPENDENCIES)


def test_calls_outside_the_system_are_ignored() -> None:
    nodes, edges = build(ObservedCall("atlasops-api", "atlasops", "database", requests=10))
    assert len(nodes) == len(IDS) and len(edges) == len(DEPENDENCIES)


@pytest.mark.parametrize(("failures", "health"), [(0, "healthy"), (4, "healthy"), (5, "degraded"), (20, "failing")])
def test_health_thresholds(failures: int, health: str) -> None:
    nodes, _ = build(ObservedCall("gateway", "orders", requests=100, failures=failures))
    assert nodes["orders"].health == health
    assert nodes["db"].health == "unknown"


def prometheus(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url="http://prometheus", transport=httpx.MockTransport(handler))


async def test_prometheus_samples_are_parsed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        query = request.url.params["query"]
        value = "NaN" if "quantile" in query else "2" if "failed" in query else "8"
        metric = {"client": "gateway", "server": "orders"}
        return httpx.Response(200, json={"data": {"result": [{"metric": metric, "value": [0, value]}]}})

    async with prometheus(handler) as client:
        assert await fetch_observed_calls(client, 5) == [ObservedCall("gateway", "orders", requests=8, failures=2)]


async def test_declared_map_survives_a_prometheus_outage() -> None:
    class FakeSession:
        async def scalars(self, statement):
            return SERVICES if "FROM services" in str(statement) else DEPENDENCIES

    app.dependency_overrides[get_session] = lambda: FakeSession()
    app.state.prometheus = prometheus(lambda _: httpx.Response(503))
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/v1/topology")
    finally:
        app.dependency_overrides.clear()
        await app.state.prometheus.aclose()
    body = response.json()
    assert response.status_code == 200
    assert body["telemetry_available"] is False
    assert {edge["status"] for edge in body["edges"]} == {"unobserved"}
