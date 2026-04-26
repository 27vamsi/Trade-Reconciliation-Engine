from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.db.base import Base
from app.models.entities import Alert, ExchangeEvent, IntentEvent, Reconciliation
from app.services.matcher import MatcherService


@pytest.mark.asyncio
async def test_matcher_flags_missing_fills():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine, expire_on_commit=False)

    async with session() as db:
        db.add(
            IntentEvent(
                intent_id="intent-1",
                symbol="BTC-USDT",
                side="buy",
                target_exchange="binance",
                intended_quantity=Decimal("0.1"),
                intended_price=Decimal("60000"),
                order_type="limit",
                intent_timestamp=datetime.now(timezone.utc) - timedelta(seconds=10),
            )
        )
        await db.commit()

        count = await MatcherService().run(db)
        recs = list((await db.execute(select(Reconciliation))).scalars().all())
        assert count == 1
        assert len(recs) == 1


@pytest.mark.asyncio
async def test_matcher_marks_matched_fill():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine, expire_on_commit=False)

    now = datetime.now(timezone.utc)
    async with session() as db:
        db.add(
            IntentEvent(
                intent_id="intent-2",
                symbol="BTC-USDT",
                side="buy",
                target_exchange="binance",
                intended_quantity=Decimal("0.1"),
                intended_price=Decimal("60000"),
                order_type="limit",
                intent_timestamp=now,
            )
        )
        db.add(
            ExchangeEvent(
                exchange="binance",
                exchange_event_id="fill-1",
                event_type="fill",
                symbol="BTC-USDT",
                side="buy",
                quantity=Decimal("0.1"),
                price=Decimal("60000"),
                fee=Decimal("1"),
                fee_currency="USDT",
                exchange_timestamp=now + timedelta(seconds=1),
                raw_payload={"id": "fill-1"},
            )
        )
        await db.commit()

        await MatcherService().run(db)
        rec = (await db.execute(select(Reconciliation))).scalars().first()
        assert rec.status == "matched"


@pytest.mark.asyncio
async def test_matcher_is_idempotent_on_rerun():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine, expire_on_commit=False)

    now = datetime.now(timezone.utc)
    async with session() as db:
        db.add(
            IntentEvent(
                intent_id="intent-3",
                symbol="ETH-USDT",
                side="buy",
                target_exchange="binance",
                intended_quantity=Decimal("1"),
                intended_price=Decimal("3000"),
                order_type="limit",
                intent_timestamp=now,
            )
        )
        db.add(
            ExchangeEvent(
                exchange="binance",
                exchange_event_id="fill-2",
                event_type="fill",
                symbol="ETH-USDT",
                side="buy",
                quantity=Decimal("1"),
                price=Decimal("3000"),
                fee=Decimal("0.1"),
                fee_currency="USDT",
                exchange_timestamp=now + timedelta(seconds=2),
                raw_payload={"id": "fill-2"},
            )
        )
        await db.commit()

        matcher = MatcherService()
        await matcher.run(db)
        await matcher.run(db)
        recs = list((await db.execute(select(Reconciliation))).scalars().all())
        assert len(recs) == 1


@pytest.mark.asyncio
async def test_matcher_generates_orphan_fill_alert():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = async_sessionmaker(engine, expire_on_commit=False)

    now = datetime.now(timezone.utc)
    async with session() as db:
        db.add(
            ExchangeEvent(
                exchange="kraken",
                exchange_event_id="fill-orphan",
                event_type="fill",
                symbol="BTC-USDT",
                side="sell",
                quantity=Decimal("0.5"),
                price=Decimal("62000"),
                fee=Decimal("0.2"),
                fee_currency="USDT",
                exchange_timestamp=now,
                raw_payload={"id": "fill-orphan"},
            )
        )
        await db.commit()

        await MatcherService().run(db)
        alerts = list((await db.execute(select(Alert).where(Alert.category == "orphan_fill"))).scalars().all())
        assert len(alerts) == 1
