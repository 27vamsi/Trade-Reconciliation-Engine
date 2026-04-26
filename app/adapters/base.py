from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import AsyncIterator, Protocol


@dataclass(frozen=True)
class NormalizedFill:
    exchange: str
    exchange_event_id: str
    symbol: str
    side: str
    quantity: Decimal
    price: Decimal
    fee: Decimal
    fee_currency: str
    exchange_timestamp: datetime
    raw_payload: dict


class ExchangeAdapter(Protocol):
    async def fetch_recent_fills(self, symbol: str, since: datetime) -> list[NormalizedFill]: ...
    async def stream_fills(self, symbols: list[str]) -> AsyncIterator[NormalizedFill]: ...
    async def fetch_balance(self, asset: str) -> Decimal: ...
