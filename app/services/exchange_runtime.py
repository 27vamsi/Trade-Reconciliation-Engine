import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
import contextlib
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from app.adapters.base import ExchangeAdapter
from app.adapters.factory import build_exchange_adapters
from app.adapters.resilience import AsyncTokenBucket, CircuitBreaker, with_retries
from app.core.config import settings
from app.models.entities import ExchangeEvent
from app.services.event_stream import EventBroadcaster


@dataclass
class ExchangeStatus:
    exchange: str
    healthy: bool = True
    reconnects: int = 0
    last_error: str | None = None
    last_fill_ingested_at: datetime | None = None
    rate_limit_state: str = "ok"


@dataclass
class ExchangeSupervisor:
    session_factory: async_sessionmaker[AsyncSession]
    broadcaster: EventBroadcaster
    adapters: dict[str, ExchangeAdapter] = field(default_factory=dict)
    statuses: dict[str, ExchangeStatus] = field(default_factory=dict)
    _task: asyncio.Task | None = None
    _stop: asyncio.Event = field(default_factory=asyncio.Event)
    buckets: dict[str, AsyncTokenBucket] = field(default_factory=dict)
    breakers: dict[str, CircuitBreaker] = field(default_factory=dict)

    def configure_default_adapters(self) -> None:
        self.adapters = build_exchange_adapters()
        self.statuses = {name: ExchangeStatus(exchange=name) for name in self.adapters}
        self.buckets = {name: AsyncTokenBucket(rate_per_second=5, capacity=10) for name in self.adapters}
        self.breakers = {name: CircuitBreaker() for name in self.adapters}

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=settings.shutdown_timeout_seconds)
            except TimeoutError:
                self._task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._task
        for adapter in self.adapters.values():
            close_fn = getattr(adapter, "close", None)
            if close_fn:
                maybe_coro = close_fn()
                if asyncio.iscoroutine(maybe_coro):
                    await maybe_coro

    async def _run(self) -> None:
        symbols = [s.strip() for s in settings.poll_symbols.split(",") if s.strip()]
        while not self._stop.is_set():
            await self._poll_all_once(symbols=symbols)
            await asyncio.sleep(settings.poll_interval_seconds)

    async def _poll_all_once(self, symbols: Iterable[str]) -> None:
        for exchange, adapter in self.adapters.items():
            status = self.statuses[exchange]
            try:
                breaker = self.breakers[exchange]
                if not breaker.can_execute():
                    status.healthy = False
                    status.last_error = "circuit_open"
                    status.rate_limit_state = "circuit_open"
                    continue
                await self.buckets[exchange].acquire()
                status.rate_limit_state = "ok"
                fills = []
                for symbol in symbols:
                    try:
                        symbol_fills = await with_retries(
                            lambda s=symbol: adapter.fetch_recent_fills(s, datetime.now(timezone.utc))
                        )
                        fills.extend(symbol_fills)
                    except Exception as symbol_exc:  # noqa: BLE001
                        await self.broadcaster.publish(
                            {
                                "event": "symbol_poll_error",
                                "exchange": exchange,
                                "symbol": symbol,
                                "error": str(symbol_exc),
                            }
                        )
                async with self.session_factory() as db:
                    for fill in fills:
                        existing = await db.scalar(
                            select(ExchangeEvent).where(
                                ExchangeEvent.exchange == fill.exchange,
                                ExchangeEvent.exchange_event_id == fill.exchange_event_id,
                            )
                        )
                        if existing:
                            continue
                        db.add(
                            ExchangeEvent(
                                exchange=fill.exchange,
                                exchange_event_id=fill.exchange_event_id,
                                event_type="fill",
                                symbol=fill.symbol,
                                side=fill.side,
                                quantity=fill.quantity,
                                price=fill.price,
                                fee=fill.fee,
                                fee_currency=fill.fee_currency,
                                exchange_timestamp=fill.exchange_timestamp,
                                raw_payload=fill.raw_payload,
                            )
                        )
                        status.last_fill_ingested_at = datetime.now(timezone.utc)
                        await self.broadcaster.publish(
                            {
                                "event": "fill_ingested",
                                "exchange": fill.exchange,
                                "symbol": fill.symbol,
                                "exchange_event_id": fill.exchange_event_id,
                            }
                        )
                    await db.commit()
                status.healthy = True
                status.last_error = None
                breaker.on_success()
            except Exception as exc:  # noqa: BLE001
                status.healthy = False
                status.reconnects += 1
                status.last_error = str(exc)
                self.breakers[exchange].on_failure()
                await self.broadcaster.publish(
                    {"event": "exchange_error", "exchange": exchange, "error": str(exc)}
                )
