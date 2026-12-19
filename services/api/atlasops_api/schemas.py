from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    database: str
    trace_id: str | None = None


class ServiceSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    kind: str
    runtime: str | None
    health_status: str
    endpoint: str | None
    created_at: datetime


class DependencySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_service_id: uuid.UUID
    target_service_id: uuid.UUID
    protocol: str
    discovery_source: str


class SystemSummary(BaseModel):
    project_name: str
    service_count: int
    dependency_count: int
    phase: str


NodeHealth = Literal["healthy", "degraded", "failing", "unknown"]

# confirmed: declared and seen in traces. unobserved: declared, but no recent
# traffic. undeclared: seen in traces, but missing from the declared architecture.
EdgeStatus = Literal["confirmed", "unobserved", "undeclared"]


class TrafficMetrics(BaseModel):
    requests_per_minute: float = 0
    error_rate: float | None = None
    p95_ms: float | None = None


class TopologyNode(TrafficMetrics):
    id: str
    name: str
    kind: str
    runtime: str | None = None
    telemetry_name: str | None = None
    declared: bool = True
    health: NodeHealth = "unknown"


class TopologyEdge(TrafficMetrics):
    id: str
    source: str
    target: str
    protocol: str
    status: EdgeStatus


class Topology(BaseModel):
    window_minutes: int
    telemetry_available: bool
    nodes: list[TopologyNode]
    edges: list[TopologyEdge]
