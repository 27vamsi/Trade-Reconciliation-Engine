from datetime import datetime, timezone
from decimal import Decimal
from typing import AsyncIterator
from app.adapters.base import ExchangeAdapter, NormalizedFill


class SimulatedExchangeAdapter(ExchangeAdapter):
    def __init__(self, exchange: str) -> None:
        self.exchange = exchange

    async def fetch_recent_fills(self, symbol: str, since: datetime) -> list[NormalizedFill]:
        return [
            NormalizedFill(
                exchange=self.exchange,
                exchange_event_id=f"{self.exchange}-seed-1",
                symbol=symbol,
                side="buy",
                quantity=Decimal("0.001"),
                price=Decimal("65000"),
                fee=Decimal("0"),
                fee_currency="USDT",
                exchange_timestamp=datetime.now(timezone.utc),
                raw_payload={"source": "simulated"},
            )
        ]

    async def stream_fills(self, symbols: list[str]) -> AsyncIterator[NormalizedFill]:
        if symbols:
            for fill in await self.fetch_recent_fills(symbols[0], datetime.now(timezone.utc)):
                yield fill

    async def fetch_balance(self, asset: str) -> Decimal:
        return Decimal("1")
