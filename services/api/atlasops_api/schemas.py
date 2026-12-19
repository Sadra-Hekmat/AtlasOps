from __future__ import annotations

import uuid
from datetime import datetime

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
