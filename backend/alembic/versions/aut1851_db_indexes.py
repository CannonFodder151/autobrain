"""AUT-1851: add composite indexes for frequent query patterns.

service_records: (vehicle_id, service_date) serves list_completed_services
which filters by vehicle_id + status and orders by service_date.
diagnostics: (vehicle_id, severity) serves severity-filtered diagnostic lists
per vehicle. diagnostics(linked_service_id) and part_movements(service_id)
serve the side-effect lookups in service_records.reconcile_part_stock and
resolve_linked_diagnostics without a full-table scan.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut1851_db_indexes"
down_revision: Union[str, Sequence[str], None] = "m3rge08"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _online() -> bool:
    return not context.is_offline_mode()


def _has_index(table: str, name: str) -> bool:
    if not _online():
        return False
    insp = sa.inspect(op.get_bind())
    return name in {ix["name"] for ix in insp.get_indexes(table)}


def upgrade() -> None:
    if not _has_index("service_records", "ix_service_records_vehicle_service_date"):
        op.create_index(
            "ix_service_records_vehicle_service_date",
            "service_records",
            ["vehicle_id", "service_date"],
        )
    if not _has_index("diagnostics", "ix_diagnostics_vehicle_severity"):
        op.create_index(
            "ix_diagnostics_vehicle_severity",
            "diagnostics",
            ["vehicle_id", "severity"],
        )
    if not _has_index("diagnostics", "ix_diagnostics_linked_service_id"):
        op.create_index(
            "ix_diagnostics_linked_service_id",
            "diagnostics",
            ["linked_service_id"],
        )
    if not _has_index("part_movements", "ix_part_movements_service_id"):
        op.create_index(
            "ix_part_movements_service_id",
            "part_movements",
            ["service_id"],
        )


def downgrade() -> None:
    if _online():
        for name, table in [
            ("ix_service_records_vehicle_service_date", "service_records"),
            ("ix_diagnostics_vehicle_severity", "diagnostics"),
            ("ix_diagnostics_linked_service_id", "diagnostics"),
            ("ix_part_movements_service_id", "part_movements"),
        ]:
            try:
                op.drop_index(name, table_name=table)
            except Exception:
                pass
