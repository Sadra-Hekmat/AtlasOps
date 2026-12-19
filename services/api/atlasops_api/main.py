from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.trace import Status, StatusCode
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from atlasops_observability import configure_telemetry, current_trace_id

from . import __version__
from .config import get_settings
from .db import engine, get_session
from .models import Project, Service, ServiceDependency
from .schemas import DependencySummary, HealthResponse, ServiceSummary, SystemSummary, Topology
from .topology import build_topology, fetch_observed_calls

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(base_url=settings.prometheus_url, timeout=3) as client:
        app.state.prometheus = client
        yield
    await engine.dispose()


app = FastAPI(
    lifespan=lifespan,
    title="AtlasOps Control Plane",
    version=__version__,
    description="Service topology and health, derived from declared metadata and live traces.",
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
    return {"name": "AtlasOps", "phase": "2", "docs": "/docs"}


@app.get(
    "/api/v1/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "The database is unavailable"}},
)
async def health(response: Response, session: AsyncSession = Depends(get_session)) -> HealthResponse:
    database_status = "ok"
    with telemetry.tracer.start_as_current_span("atlasops.database.health") as span:
        # Health routes are excluded from request tracing, so this is the root
        # span: its trace ID only exists inside this block.
        trace_id = current_trace_id()
        try:
            await session.execute(text("SELECT 1"))
        except Exception as exc:
            database_status = "unavailable"
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            logger.exception("Database health check failed")
    health_counter.add(1, {"database": database_status})
    healthy = database_status == "ok"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        service=settings.service_name,
        version=__version__,
        database=database_status,
        trace_id=trace_id,
    )


@app.get("/api/v1/services", response_model=list[ServiceSummary])
async def list_services(session: AsyncSession = Depends(get_session)) -> list[Service]:
    return list(await session.scalars(select(Service).order_by(Service.name)))


@app.get("/api/v1/dependencies", response_model=list[DependencySummary])
async def list_dependencies(session: AsyncSession = Depends(get_session)) -> list[ServiceDependency]:
    return list(await session.scalars(select(ServiceDependency).order_by(ServiceDependency.protocol)))


@app.get("/api/v1/topology", response_model=Topology)
async def get_topology(
    request: Request,
    window_minutes: Annotated[int, Query(ge=1, le=1440)] = 5,
    session: AsyncSession = Depends(get_session),
) -> Topology:
    services = list(await session.scalars(select(Service)))
    dependencies = list(await session.scalars(select(ServiceDependency)))
    try:
        calls = await fetch_observed_calls(request.app.state.prometheus, window_minutes)
    except (httpx.HTTPError, ValueError, KeyError):
        # The declared map is still useful without live data.
        logger.exception("Could not read live topology from Prometheus")
        calls = None
    return build_topology(services, dependencies, calls, window_minutes)


@app.get("/api/v1/system", response_model=SystemSummary)
async def system_summary(session: AsyncSession = Depends(get_session)) -> SystemSummary:
    row = (
        await session.execute(
            select(
                select(Project.name).order_by(Project.created_at).limit(1).scalar_subquery().label("project_name"),
                select(func.count()).select_from(Service).scalar_subquery().label("service_count"),
                select(func.count()).select_from(ServiceDependency).scalar_subquery().label("dependency_count"),
            )
        )
    ).one()
    return SystemSummary(
        project_name=row.project_name or "Unconfigured",
        service_count=row.service_count,
        dependency_count=row.dependency_count,
        phase="Topology",
    )
