"""Create Phase 1 control-plane tables and seed demo services.

Revision ID: 20260727_0001
Revises:
Create Date: 2026-07-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260727_0001"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False, unique=True),
        sa.Column("slug", sa.String(length=120), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "services",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("runtime", sa.String(length=80), nullable=True),
        sa.Column("health_status", sa.String(length=20), nullable=False, server_default="unknown"),
        sa.Column("endpoint", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "name", name="uq_services_project_name"),
    )
    op.create_table(
        "service_dependencies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_service_id", sa.Uuid(), sa.ForeignKey("services.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_service_id", sa.Uuid(), sa.ForeignKey("services.id", ondelete="CASCADE"), nullable=False),
        sa.Column("protocol", sa.String(length=40), nullable=False),
        sa.Column("discovery_source", sa.String(length=40), nullable=False, server_default="declared"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source_service_id", "target_service_id", "protocol", name="uq_dependency_edge"),
    )
    op.create_table(
        "ingestion_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("event_type", sa.String(length=120), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    project_id = "00000000-0000-0000-0000-000000000001"
    service_rows = [
        ("00000000-0000-0000-0000-000000000101", "ParcelFlow Gateway", "service", "Python/FastAPI", "http://parcelflow-gateway:8100"),
        ("00000000-0000-0000-0000-000000000102", "Orders API", "service", "Python/FastAPI", "http://orders-api:8101"),
        ("00000000-0000-0000-0000-000000000103", "Payments API", "service", "Python/FastAPI", "http://payments-api:8102"),
        ("00000000-0000-0000-0000-000000000104", "Notification Worker", "worker", "Python/aio-pika", "http://notification-worker:8103"),
        ("00000000-0000-0000-0000-000000000105", "ParcelFlow PostgreSQL", "database", "PostgreSQL 16", None),
        ("00000000-0000-0000-0000-000000000106", "RabbitMQ", "queue", "RabbitMQ 4", None),
    ]
    op.execute(
        sa.text(
            "INSERT INTO projects (id, name, slug, description) "
            "VALUES (CAST(:id AS UUID), :name, :slug, :description)"
        ).bindparams(
            id=project_id,
            name="ParcelFlow",
            slug="parcelflow",
            description="Instrumented demo application used to develop AtlasOps.",
        )
    )
    for service_id, name, kind, runtime, endpoint in service_rows:
        op.execute(
            sa.text(
                "INSERT INTO services (id, project_id, name, kind, runtime, health_status, endpoint) "
                "VALUES (CAST(:id AS UUID), CAST(:project_id AS UUID), :name, :kind, :runtime, 'unknown', :endpoint)"
            ).bindparams(
                id=service_id,
                project_id=project_id,
                name=name,
                kind=kind,
                runtime=runtime,
                endpoint=endpoint,
            )
        )

    dependencies = [
        ("00000000-0000-0000-0000-000000001001", service_rows[0][0], service_rows[1][0], "http"),
        ("00000000-0000-0000-0000-000000001002", service_rows[0][0], service_rows[2][0], "http"),
        ("00000000-0000-0000-0000-000000001003", service_rows[0][0], service_rows[5][0], "amqp"),
        ("00000000-0000-0000-0000-000000001004", service_rows[3][0], service_rows[5][0], "amqp"),
        ("00000000-0000-0000-0000-000000001005", service_rows[1][0], service_rows[4][0], "postgres"),
    ]
    for dep_id, source_id, target_id, protocol in dependencies:
        op.execute(
            sa.text(
                "INSERT INTO service_dependencies "
                "(id, source_service_id, target_service_id, protocol, discovery_source) "
                "VALUES (CAST(:id AS UUID), CAST(:source_id AS UUID), CAST(:target_id AS UUID), :protocol, 'declared')"
            ).bindparams(id=dep_id, source_id=source_id, target_id=target_id, protocol=protocol)
        )


def downgrade() -> None:
    op.drop_table("ingestion_events")
    op.drop_table("service_dependencies")
    op.drop_table("services")
    op.drop_table("projects")
