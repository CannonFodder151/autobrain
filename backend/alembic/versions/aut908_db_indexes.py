"""AUT-908 (AUT-1851): composite indexes on service_records and diagnostics.

Adds (vehicle_id, service_date) on service_records and (vehicle_id, severity)
on diagnostics to support the common filtered queries in the service layer.
DDL guarded so DBs where the indexes already exist apply cleanly as no-ops.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "aut908_db_indexes"
down_revision: Union[str, None] = "aut1658_reminder_cycle"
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
    if not _has_index("service_records", "ix_service_records_vehicle_id_service_date"):
        op.create_index(
            "ix_service_records_vehicle_id_service_date",
            "service_records",
            ["vehicle_id", "service_date"],
        )
    if not _has_index("diagnostics", "ix_diagnostics_vehicle_id_severity"):
        op.create_index(
            "ix_diagnostics_vehicle_id_severity",
            "diagnostics",
            ["vehicle_id", "severity"],
        )

def downgrade() -> None:
    if _online():
        for table, name in (("service_records", "ix_service_records_vehicle_id_service_date"),
                            ("diagnostics", "ix_diagnostics_vehicle_id_severity")):
            try:
                op.drop_index(name, table_name=table)
            except Exception:
                pass
