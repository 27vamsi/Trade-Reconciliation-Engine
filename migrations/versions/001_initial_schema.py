"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-04-25

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "exchange_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exchange", sa.Text(), nullable=False),
        sa.Column("exchange_event_id", sa.Text(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("side", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Numeric(36, 18), nullable=True),
        sa.Column("price", sa.Numeric(36, 18), nullable=True),
        sa.Column("fee", sa.Numeric(36, 18), nullable=True),
        sa.Column("fee_currency", sa.Text(), nullable=True),
        sa.Column("exchange_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("raw_payload", postgresql.JSONB(), nullable=False),
        sa.UniqueConstraint("exchange", "exchange_event_id"),
    )
    op.create_index("idx_fill_exchange_timestamp", "exchange_events", ["exchange", "exchange_timestamp"])
    op.create_index("idx_fill_symbol_side", "exchange_events", ["symbol", "side", "exchange_timestamp"])

    op.create_table(
        "intent_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intent_id", sa.Text(), unique=True, nullable=False),
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("side", sa.Text(), nullable=False),
        sa.Column("target_exchange", sa.Text(), nullable=False),
        sa.Column("intended_quantity", sa.Numeric(36, 18), nullable=False),
        sa.Column("intended_price", sa.Numeric(36, 18), nullable=True),
        sa.Column("order_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        sa.Column("intent_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("metadata", postgresql.JSONB(), nullable=True),
    )
    op.create_index("idx_intent_status_timestamp", "intent_events", ["status", "intent_timestamp"])

    op.create_table(
        "reconciliations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intent_id", sa.Text(), sa.ForeignKey("intent_events.intent_id"), nullable=False, unique=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("matched_event_ids", sa.JSON(), default=list),
        sa.Column("matched_quantity", sa.Numeric(36, 18), nullable=True),
        sa.Column("matched_avg_price", sa.Numeric(36, 18), nullable=True),
        sa.Column("discrepancy_bps", sa.Integer(), nullable=True),
        sa.Column("flags", sa.JSON(), default=list),
        sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_index("idx_reconciliation_intent_id", "reconciliations", ["intent_id"])

    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intent_id", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("severity", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("delivered", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("alerts")
    op.drop_table("reconciliations")
    op.drop_table("intent_events")
    op.drop_table("exchange_events")
