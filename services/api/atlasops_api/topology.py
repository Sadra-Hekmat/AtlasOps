"""Compare the declared architecture with the calls observed in distributed traces.

Tempo condenses traces into service-graph metrics and writes them to Prometheus.
This module reads those metrics and merges them with the declared dependencies.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Iterable
from dataclasses import dataclass

import httpx

from .models import Service, ServiceDependency
from .schemas import EdgeStatus, NodeHealth, Topology, TopologyEdge, TopologyNode

DEGRADED_ERROR_RATE = 0.05
FAILING_ERROR_RATE = 0.20

# Tempo's name for callers outside the traced system, such as a browser or curl.
EXTERNAL_CALLER = "user"


@dataclass(frozen=True)
class ObservedCall:
    """Traffic from one telemetry name to another within the time window."""

    client: str
    server: str
    connection_type: str = ""
    requests: float = 0
    failures: float = 0
    p95_ms: float | None = None


async def fetch_observed_calls(client: httpx.AsyncClient, window_minutes: int) -> list[ObservedCall]:
    async def query(promql: str) -> dict[tuple[str, str, str], float]:
        response = await client.get("/api/v1/query", params={"query": promql})
        response.raise_for_status()
        values = {}
        for sample in response.json()["data"]["result"]:
            labels = sample["metric"]
            key = (labels["client"], labels["server"], labels.get("connection_type", ""))
            values[key] = float(sample["value"][1])
        return values

    by = "client, server, connection_type"

    def recent(metric: str) -> str:
        # increase() needs two different samples, so it reports 0 for a connection
        # whose first sample already holds its count. A series that did not exist
        # at the start of the window is entirely recent: use its value as is.
        window = f"{window_minutes}m"
        return f"(({metric} unless {metric} offset {window}) or increase({metric}[{window}]))"

    requests, failures, p95 = await asyncio.gather(
        query(f"sum by ({by}) ({recent('traces_service_graph_request_total')})"),
        query(f"sum by ({by}) ({recent('traces_service_graph_request_failed_total')})"),
        query(
            f"histogram_quantile(0.95, sum by ({by}, le) "
            f"({recent('traces_service_graph_request_server_seconds_bucket')}))"
        ),
    )
    return [
        ObservedCall(
            client=key[0],
            server=key[1],
            connection_type=key[2],
            requests=count,
            failures=failures.get(key, 0),
            p95_ms=p95[key] * 1000 if math.isfinite(p95.get(key, math.nan)) else None,
        )
        for key, count in requests.items()
        if count > 0
    ]


class _Traffic:
    """Running totals for one node or edge."""

    def __init__(self) -> None:
        self.requests = 0.0
        self.failures = 0.0
        self.p95_ms: float | None = None

    def add(self, call: ObservedCall) -> None:
        self.requests += call.requests
        self.failures += call.failures
        if call.p95_ms is not None:
            # Percentiles cannot be averaged, so report the slowest caller.
            self.p95_ms = max(self.p95_ms or 0, call.p95_ms)

    @property
    def error_rate(self) -> float | None:
        return min(self.failures / self.requests, 1) if self.requests else None

    @property
    def health(self) -> NodeHealth:
        if self.error_rate is None:
            return "unknown"
        if self.error_rate >= FAILING_ERROR_RATE:
            return "failing"
        return "degraded" if self.error_rate >= DEGRADED_ERROR_RATE else "healthy"


def build_topology(
    services: Iterable[Service],
    dependencies: Iterable[ServiceDependency],
    calls: Iterable[ObservedCall] | None,
    window_minutes: int,
) -> Topology:
    """Merge both views. `calls` is None when telemetry could not be read."""

    services = list(services)
    ids = {service.telemetry_name: str(service.id) for service in services if service.telemetry_name}
    queue_ids = {str(service.id) for service in services if service.kind == "queue"}
    declared = {(str(d.source_service_id), str(d.target_service_id)): d for d in dependencies}

    discovered: dict[str, TopologyNode] = {}
    node_traffic: dict[str, _Traffic] = {}
    edge_traffic: dict[tuple[str, str], _Traffic] = {}
    edge_protocols: dict[tuple[str, str], str] = {}

    def resolve(name: str, kind: str) -> str:
        if name in ids:
            return ids[name]
        node_id = f"observed:{name}"
        discovered.setdefault(node_id, TopologyNode(id=node_id, name=name, kind=kind, declared=False))
        return node_id

    for call in calls or []:
        if call.client not in ids and call.server not in ids:
            continue  # Unrelated to this system, for example AtlasOps using its own database.

        target = resolve(call.server, "database" if call.connection_type == "database" else "service")
        node_traffic.setdefault(target, _Traffic()).add(call)
        if call.client == EXTERNAL_CALLER:
            continue
        source = resolve(call.client, "service")

        edges = [(source, target)]
        if call.connection_type == "messaging_system":
            # Traces link producer and consumer directly. If one declared queue
            # connects to either of them, show the traffic passing through it.
            queues = {b for a, b in declared if a in (source, target) and b in queue_ids}
            if len(queues) == 1:
                queue = queues.pop()
                edges = [(source, queue), (target, queue)]
                node_traffic.setdefault(queue, _Traffic()).add(call)
        for edge in edges:
            edge_traffic.setdefault(edge, _Traffic()).add(call)
            edge_protocols[edge] = {"messaging_system": "amqp", "database": "sql"}.get(call.connection_type, "http")

    def metrics(traffic: _Traffic | None) -> dict[str, float | None]:
        if traffic is None:
            return {}
        return {
            "requests_per_minute": traffic.requests / window_minutes,
            "error_rate": traffic.error_rate,
            "p95_ms": traffic.p95_ms,
        }

    nodes = [
        TopologyNode(
            id=str(service.id),
            name=service.name,
            kind=service.kind,
            runtime=service.runtime,
            telemetry_name=service.telemetry_name,
        )
        for service in services
    ] + list(discovered.values())
    nodes = [
        node.model_copy(
            update={**metrics(traffic := node_traffic.get(node.id)), "health": (traffic or _Traffic()).health}
        )
        for node in nodes
    ]

    def edge(key: tuple[str, str], status: EdgeStatus) -> TopologyEdge:
        return TopologyEdge(
            id=f"{key[0]}->{key[1]}",
            source=key[0],
            target=key[1],
            protocol=declared[key].protocol if key in declared else edge_protocols[key],
            status=status,
            **metrics(edge_traffic.get(key)),
        )

    edges = [edge(key, "confirmed" if key in edge_traffic else "unobserved") for key in declared]
    edges += [edge(key, "undeclared") for key in edge_traffic if key not in declared]

    return Topology(
        window_minutes=window_minutes,
        telemetry_available=calls is not None,
        nodes=sorted(nodes, key=lambda node: node.name),
        edges=sorted(edges, key=lambda item: item.id),
    )
