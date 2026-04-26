from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.models.entities import ExchangeEvent, IntentEvent, Reconciliation
from app.services.matcher import MatcherService


@pytest.mark.asyncio
async def test_integration_intent_fill_to_matched_reconciliation():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine, expire_on_commit=False)

    now = datetime.now(timezone.utc)
    async with session() as db:
        db.add(
            IntentEvent(
                intent_id="integration-intent-1",
                symbol="BTC-USDT",
                side="buy",
                target_exchange="binance",
                intended_quantity=Decimal("0.10000000"),
                intended_price=Decimal("60000"),
                order_type="limit",
                intent_timestamp=now,
            )
        )
        db.add(
            ExchangeEvent(
                exchange="binance",
                exchange_event_id="integration-fill-1",
                event_type="fill",
                symbol="BTC-USDT",
                side="buy",
                quantity=Decimal("0.10000000"),
                price=Decimal("60000"),
                fee=Decimal("0.1"),
                fee_currency="USDT",
                exchange_timestamp=now + timedelta(seconds=1),
                raw_payload={"id": "integration-fill-1"},
            )
        )
        await db.commit()

        processed = await MatcherService().run(db)
        updated_intent = await db.scalar(
            select(IntentEvent).where(IntentEvent.intent_id == "integration-intent-1")
        )
        rec = await db.scalar(
            select(Reconciliation).where(Reconciliation.intent_id == "integration-intent-1")
        )

        assert processed == 1
        assert updated_intent is not None
        assert updated_intent.status == "matched"
        assert rec is not None
        assert rec.status == "matched"


@pytest.mark.asyncio
async def test_integration_duplicate_exchange_event_is_rejected():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine, expire_on_commit=False)

    now = datetime.now(timezone.utc)
    async with session() as db:
        db.add(
            ExchangeEvent(
                exchange="binance",
                exchange_event_id="duplicate-fill",
                event_type="fill",
                symbol="ETH-USDT",
                side="sell",
                quantity=Decimal("0.5"),
                price=Decimal("3000"),
                fee=Decimal("0.01"),
                fee_currency="USDT",
                exchange_timestamp=now,
                raw_payload={"id": "duplicate-fill"},
            )
        )
        await db.commit()

        db.add(
            ExchangeEvent(
                exchange="binance",
                exchange_event_id="duplicate-fill",
                event_type="fill",
                symbol="ETH-USDT",
                side="sell",
                quantity=Decimal("0.5"),
                price=Decimal("3000"),
                fee=Decimal("0.01"),
                fee_currency="USDT",
                exchange_timestamp=now + timedelta(seconds=1),
                raw_payload={"id": "duplicate-fill-2"},
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()
