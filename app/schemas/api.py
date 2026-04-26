from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, Field


class IntentCreate(BaseModel):
    intent_id: str
    symbol: str
    side: str
    target_exchange: str
    intended_quantity: Decimal
    intended_price: Decimal | None = None
    order_type: str
    intent_timestamp: datetime
    metadata: dict | None = None


class ReconciliationOut(BaseModel):
    intent_id: str
    status: str
    matched_quantity: Decimal | None = None
    matched_avg_price: Decimal | None = None
    discrepancy_bps: int | None = None
    flags: list[str] = Field(default_factory=list)


class AlertOut(BaseModel):
    id: int
    intent_id: str | None = None
    category: str
    severity: str
    message: str
    delivered: bool = False
    created_at: datetime


class PaginatedResponse(BaseModel):
    items: list[dict]
    next_cursor: str | None = None
    has_more: bool = False
