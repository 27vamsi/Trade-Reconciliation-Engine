import argparse
import asyncio
import statistics
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.models.entities import ExchangeEvent, IntentEvent
from app.services.matcher import MatcherService


async def seed_dataset(session_factory: async_sessionmaker, intents: int) -> None:
    now = datetime.now(timezone.utc)
    async with session_factory() as db:
        for i in range(intents):
            intent_id = f"bench-intent-{i}"
            db.add(
                IntentEvent(
                    intent_id=intent_id,
                    symbol="BTC-USDT",
                    side="buy",
                    target_exchange="binance",
                    intended_quantity=Decimal("0.1"),
                    intended_price=Decimal("60000"),
                    order_type="limit",
                    intent_timestamp=now + timedelta(milliseconds=i),
                )
            )
            db.add(
                ExchangeEvent(
                    exchange="binance",
                    exchange_event_id=f"bench-fill-{i}",
                    event_type="fill",
                    symbol="BTC-USDT",
                    side="buy",
                    quantity=Decimal("0.1"),
                    price=Decimal("60000"),
                    fee=Decimal("0.1"),
                    fee_currency="USDT",
                    exchange_timestamp=now + timedelta(milliseconds=i + 1),
                    raw_payload={"id": f"bench-fill-{i}"},
                )
            )
        await db.commit()


async def benchmark(database_url: str, intents: int, runs: int) -> None:
    engine = create_async_engine(database_url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    await seed_dataset(session_factory, intents=intents)

    matcher = MatcherService()
    timings_ms: list[float] = []
    processed: list[int] = []

    for _ in range(runs):
        async with session_factory() as db:
            start = time.perf_counter()
            count = await matcher.run(db)
            elapsed_ms = (time.perf_counter() - start) * 1000
            timings_ms.append(elapsed_ms)
            processed.append(count)

    p50 = statistics.median(timings_ms)
    p95 = statistics.quantiles(timings_ms, n=20)[18] if len(timings_ms) >= 20 else max(timings_ms)

    print(f"Dataset intents: {intents}")
    print(f"Runs: {runs}")
    print(f"Processed per run: {processed}")
    print(f"Latency p50: {p50:.2f} ms")
    print(f"Latency p95: {p95:.2f} ms")
    print(f"Latency max: {max(timings_ms):.2f} ms")

    await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark matcher reconciliation latency")
    parser.add_argument(
        "--database-url",
        default="sqlite+aiosqlite:///./benchmark_reconcile.db",
        help="Database URL for benchmark run",
    )
    parser.add_argument("--intents", type=int, default=500, help="Number of intents/fills to seed")
    parser.add_argument("--runs", type=int, default=10, help="Benchmark runs")
    args = parser.parse_args()

    asyncio.run(benchmark(database_url=args.database_url, intents=args.intents, runs=args.runs))


if __name__ == "__main__":
    main()
