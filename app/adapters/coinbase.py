import base64
import hashlib
import hmac
import time
from datetime import datetime, timezone
from decimal import Decimal
import httpx
from app.adapters.base import ExchangeAdapter, NormalizedFill


class CoinbaseAdapter(ExchangeAdapter):
    def __init__(
        self,
        api_key: str,
        api_secret: str,
        passphrase: str,
        sandbox: bool = True,
    ) -> None:
        self.api_key = api_key
        self.api_secret = base64.b64decode(api_secret)
        self.passphrase = passphrase
        self.base_url = (
            "https://api-public.sandbox.exchange.coinbase.com"
            if sandbox
            else "https://api.exchange.coinbase.com"
        )
        self._client = httpx.AsyncClient(timeout=10)

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _to_exchange_symbol(symbol: str) -> str:
        return symbol

    @staticmethod
    def _to_normalized_symbol(product_id: str) -> str:
        return product_id

    def _build_headers(self, method: str, request_path: str, body: str = "") -> dict[str, str]:
        timestamp = str(time.time())
        message = f"{timestamp}{method.upper()}{request_path}{body}"
        signature = hmac.new(self.api_secret, message.encode(), hashlib.sha256).digest()
        signature_b64 = base64.b64encode(signature).decode()
        return {
            "CB-ACCESS-KEY": self.api_key,
            "CB-ACCESS-SIGN": signature_b64,
            "CB-ACCESS-TIMESTAMP": timestamp,
            "CB-ACCESS-PASSPHRASE": self.passphrase,
            "Content-Type": "application/json",
        }

    async def fetch_recent_fills(self, symbol: str, since: datetime) -> list[NormalizedFill]:
        product_id = self._to_exchange_symbol(symbol)
        request_path = f"/fills?product_id={product_id}&limit=100"
        headers = self._build_headers("GET", request_path)
        resp = await self._client.get(f"{self.base_url}{request_path}", headers=headers)
        resp.raise_for_status()
        payload = resp.json()

        fills: list[NormalizedFill] = []
        for row in payload:
            created_at = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
            if created_at < since:
                continue
            fills.append(
                NormalizedFill(
                    exchange="coinbase",
                    exchange_event_id=str(row["trade_id"]),
                    symbol=self._to_normalized_symbol(row["product_id"]),
                    side=row["side"],
                    quantity=Decimal(row["size"]),
                    price=Decimal(row["price"]),
                    fee=Decimal(row.get("fee", "0")),
                    fee_currency=row["product_id"].split("-")[-1],
                    exchange_timestamp=created_at.astimezone(timezone.utc),
                    raw_payload=row,
                )
            )
        return fills

    async def stream_fills(self, symbols: list[str]):
        now = datetime.now(timezone.utc)
        for symbol in symbols:
            for fill in await self.fetch_recent_fills(symbol, now):
                yield fill

    async def fetch_balance(self, asset: str) -> Decimal:
        request_path = "/accounts"
        headers = self._build_headers("GET", request_path)
        resp = await self._client.get(f"{self.base_url}{request_path}", headers=headers)
        resp.raise_for_status()
        payload = resp.json()
        for account in payload:
            if account.get("currency") == asset:
                return Decimal(account.get("balance", "0"))
        return Decimal("0")
