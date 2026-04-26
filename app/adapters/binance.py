import hashlib
import hmac
import time
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import urlencode
import httpx
from app.adapters.base import ExchangeAdapter, NormalizedFill


class BinanceAdapter(ExchangeAdapter):
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True) -> None:
        self.api_key = api_key
        self.api_secret = api_secret.encode()
        self.base_url = (
            "https://testnet.binance.vision" if testnet else "https://api.binance.com"
        )
        self._client = httpx.AsyncClient(timeout=10)

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _to_exchange_symbol(symbol: str) -> str:
        return symbol.replace("-", "")

    @staticmethod
    def _to_normalized_symbol(symbol: str) -> str:
        # Binance spot symbols are ambiguous without metadata; keep common USDT split for demo.
        for quote in ("USDT", "USD", "BTC", "ETH"):
            if symbol.endswith(quote):
                base = symbol[: -len(quote)]
                return f"{base}-{quote}"
        return symbol

    def _sign_params(self, params: dict[str, str]) -> str:
        query = urlencode(params)
        signature = hmac.new(self.api_secret, query.encode(), hashlib.sha256).hexdigest()
        return f"{query}&signature={signature}"

    async def fetch_recent_fills(self, symbol: str, since: datetime) -> list[NormalizedFill]:
        exchange_symbol = self._to_exchange_symbol(symbol)
        params = {
            "symbol": exchange_symbol,
            "timestamp": str(int(time.time() * 1000)),
            "recvWindow": "10000",
        }
        query = self._sign_params(params)
        headers = {"X-MBX-APIKEY": self.api_key}
        resp = await self._client.get(f"{self.base_url}/api/v3/myTrades?{query}", headers=headers)
        resp.raise_for_status()
        data = resp.json()

        fills: list[NormalizedFill] = []
        since_ms = int(since.timestamp() * 1000)
        for row in data:
            if int(row["time"]) < since_ms:
                continue
            fills.append(
                NormalizedFill(
                    exchange="binance",
                    exchange_event_id=str(row["id"]),
                    symbol=self._to_normalized_symbol(row["symbol"]),
                    side="buy" if row["isBuyer"] else "sell",
                    quantity=Decimal(row["qty"]),
                    price=Decimal(row["price"]),
                    fee=Decimal(row["commission"]),
                    fee_currency=row["commissionAsset"],
                    exchange_timestamp=datetime.fromtimestamp(row["time"] / 1000, tz=timezone.utc),
                    raw_payload=row,
                )
            )
        return fills

    async def stream_fills(self, symbols: list[str]):
        # Keep REST-only polling for production safety baseline; websocket can be layered next.
        now = datetime.now(timezone.utc)
        for symbol in symbols:
            fills = await self.fetch_recent_fills(symbol, now)
            for fill in fills:
                yield fill

    async def fetch_balance(self, asset: str) -> Decimal:
        params = {"timestamp": str(int(time.time() * 1000)), "recvWindow": "10000"}
        query = self._sign_params(params)
        headers = {"X-MBX-APIKEY": self.api_key}
        resp = await self._client.get(f"{self.base_url}/api/v3/account?{query}", headers=headers)
        resp.raise_for_status()
        payload = resp.json()
        for balance in payload.get("balances", []):
            if balance.get("asset") == asset:
                return Decimal(balance.get("free", "0")) + Decimal(balance.get("locked", "0"))
        return Decimal("0")
