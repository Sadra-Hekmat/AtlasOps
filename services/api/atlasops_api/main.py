from __future__ import annotations

import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.trace import Status, StatusCode
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from atlasops_observability import configure_telemetry, current_trace_id

from . import __version__
from .config import get_settings
from .db import engine, get_session
from .models import Project, Service, ServiceDependency
from .schemas import DependencySummary, HealthResponse, ServiceSummary, SystemSummary

settings = get_settings()
app = FastAPI(
    title="AtlasOps Control Plane",
    version=__version__,
    description="Phase 1 API foundation for topology, deployments, telemetry, and incidents.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
telemetry = configure_telemetry(settings.service_name, app=app, sqlalchemy_engine=engine)
health_counter = telemetry.meter.create_counter(
    "atlasops.health_checks",
    description="Number of AtlasOps health checks",
)
logger = logging.getLogger("atlasops.api")


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {"name": "AtlasOps", "phase": "1", "docs": "/docs"}


@app.get("/api/v1/health", response_model=HealthResponse)
async def health(session: AsyncSession = Depends(get_session)) -> HealthResponse:
    database_status = "ok"
    with telemetry.tracer.start_as_current_span("atlasops.database.health") as span:
        try:
            await session.execute(text("SELECT 1"))
        except Exception as exc:
            database_status = "unavailable"
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            logger.exception("Database health check failed")
    health_counter.add(1, {"database": database_status})
    return HealthResponse(
        status="ok" if database_status == "ok" else "degraded",
        service=settings.service_name,
        version=__version__,
        database=database_status,
        trace_id=current_trace_id(),
    )


@app.get("/api/v1/services", response_model=list[ServiceSummary])
async def list_services(session: AsyncSession = Depends(get_session)) -> list[Service]:
    result = await session.scalars(select(Service).order_by(Service.name))
    return list(result)


@app.get("/api/v1/dependencies", response_model=list[DependencySummary])
async def list_dependencies(session: AsyncSession = Depends(get_session)) -> list[DependencySummary]:
    rows = (await session.execute(select(ServiceDependency).order_by(ServiceDependency.protocol))).scalars()
    return [
        DependencySummary(
            id=row.id,
            source_service_id=row.source_service_id,
            target_service_id=row.target_service_id,
            protocol=row.protocol,
            discovery_source=row.discovery_source,
        )
        for row in rows
    ]


@app.get("/api/v1/system", response_model=SystemSummary)
async def system_summary(session: AsyncSession = Depends(get_session)) -> SystemSummary:
    project_name = await session.scalar(select(Project.name).limit(1)) or "Unconfigured"
    service_count = await session.scalar(select(func.count()).select_from(Service)) or 0
    dependency_count = await session.scalar(select(func.count()).select_from(ServiceDependency)) or 0
    return SystemSummary(
        project_name=project_name,
        service_count=service_count,
        dependency_count=dependency_count,
        phase="Foundation",
    )
