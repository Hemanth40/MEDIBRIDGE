"""Phase 6: multi-source fulfilment engine support and partner reassignment.

Revision ID: 0006_phase6_fulfilment
Revises: 0005_phase5_partners_proc
Create Date: 2026-12-25 13:10:00+00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_phase6_fulfilment"
down_revision: Union[str, Sequence[str], None] = "0005_phase5_partners_proc"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column(
            "needs_intervention",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "orders",
        sa.Column("intervention_reason", sa.Text(), nullable=True),
    )

    # Allow historical rejected/expired procurement requests per fulfilment while
    # enforcing at most one active sourcing request at a time.
    op.drop_constraint("uq_proc_req_fulfilment", "procurement_requests", type_="unique")
    op.create_index("ix_proc_req_fulfilment", "procurement_requests", ["fulfilment_id"])
    op.create_index(
        "uq_proc_req_active_ful",
        "procurement_requests",
        ["fulfilment_id"],
        unique=True,
        postgresql_where=sa.text(
            "status NOT IN ('REJECTED', 'CANCELLED', 'EXPIRED')"
        ),
    )


def downgrade() -> None:
    op.drop_index("uq_proc_req_active_ful", table_name="procurement_requests")
    op.drop_index("ix_proc_req_fulfilment", table_name="procurement_requests")
    op.create_unique_constraint(
        "uq_proc_req_fulfilment", "procurement_requests", ["fulfilment_id"]
    )
    op.drop_column("orders", "intervention_reason")
    op.drop_column("orders", "needs_intervention")
