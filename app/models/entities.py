from datetime import datetime
from decimal import Decimal
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base


class ExchangeEvent(Base):
    __tablename__ = "exchange_events"
    __table_args__ = (
        UniqueConstraint("exchange", "exchange_event_id"),
        Index("idx_fill_exchange_timestamp", "exchange", "exchange_timestamp"),
        Index("idx_fill_symbol_side", "symbol", "side", "exchange_timestamp"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    exchange: Mapped[str] = mapped_column(Text, nullable=False)
    exchange_event_id: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    symbol: Mapped[str] = mapped_column(Text, nullable=False)
    side: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(36, 18), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(36, 18), nullable=True)
    fee: Mapped[Decimal | None] = mapped_column(Numeric(36, 18), nullable=True)
    fee_currency: Mapped[str | None] = mapped_column(Text, nullable=True)
    exchange_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    raw_payload: Mapped[dict] = mapped_column(JSON().with_variant(JSONB, "postgresql"), nullable=False)


class IntentEvent(Base):
    __tablename__ = "intent_events"
    __table_args__ = (
        Index("idx_intent_status_timestamp", "status", "intent_timestamp"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    intent_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    symbol: Mapped[str] = mapped_column(Text, nullable=False)
    side: Mapped[str] = mapped_column(Text, nullable=False)
    target_exchange: Mapped[str] = mapped_column(Text, nullable=False)
    intended_quantity: Mapped[Decimal] = mapped_column(Numeric(36, 18), nullable=False)
    intended_price: Mapped[Decimal | None] = mapped_column(Numeric(36, 18), nullable=True)
    order_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    intent_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    metadata_json: Mapped[dict | None] = mapped_column(
        "metadata", JSON().with_variant(JSONB, "postgresql"), nullable=True
    )


class Reconciliation(Base):
    __tablename__ = "reconciliations"
    __table_args__ = (
        Index("idx_reconciliation_intent_id", "intent_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    intent_id: Mapped[str] = mapped_column(ForeignKey("intent_events.intent_id"), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    matched_event_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    matched_quantity: Mapped[Decimal | None] = mapped_column(Numeric(36, 18), nullable=True)
    matched_avg_price: Mapped[Decimal | None] = mapped_column(Numeric(36, 18), nullable=True)
    discrepancy_bps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    reconciled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    intent_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    delivered: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
