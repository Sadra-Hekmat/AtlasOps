"""Add the name each service uses in telemetry.

Revision ID: 20261219_0002
Revises: 20260727_0001
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261219_0002"
down_revision: str | None = "20260727_0001"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

# RabbitMQ is absent: traces connect producer and consumer directly, without naming the broker.
TELEMETRY_NAMES = {
    "00000000-0000-0000-0000-000000000101": "parcelflow-gateway",
    "00000000-0000-0000-0000-000000000102": "parcelflow-orders-api",
    "00000000-0000-0000-0000-000000000103": "parcelflow-payments-api",
    "00000000-0000-0000-0000-000000000104": "parcelflow-notification-worker",
    "00000000-0000-0000-0000-000000000105": "parcelflow",  # traces identify a database by its name
}


def upgrade() -> None:
    op.add_column("services", sa.Column("telemetry_name", sa.String(length=160), nullable=True))
    op.create_unique_constraint("uq_services_project_telemetry_name", "services", ["project_id", "telemetry_name"])
    for service_id, telemetry_name in TELEMETRY_NAMES.items():
        op.execute(
            sa.text("UPDATE services SET telemetry_name = :name WHERE id = CAST(:id AS UUID)").bindparams(
                name=telemetry_name, id=service_id
            )
        )


def downgrade() -> None:
    op.drop_constraint("uq_services_project_telemetry_name", "services")
    op.drop_column("services", "telemetry_name")
