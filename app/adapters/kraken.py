import base64
import hashlib
import hmac
import time
import urllib.parse
from datetime import datetime, timezone
from decimal import Decimal
import httpx
from app.adapters.base import ExchangeAdapter, NormalizedFill


class KrakenAdapter(ExchangeAdapter):
    def __init__(self, api_key: str, api_secret: str, sandbox: bool = False) -> None:
        self.api_key = api_key
        self.api_secret = base64.b64decode(api_secret)
        # Kraken does not expose a full-featured public spot sandbox; keep flag for future.
        self.base_url = "https://api.kraken.com" if not sandbox else "https://api.kraken.com"
        self._client = httpx.AsyncClient(timeout=10)

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _to_normalized_symbol(pair: str) -> str:
        # Common normalization for Kraken pairs like XXBTZUSD -> BTC-USD.
        normalized = (
            pair.replace("XBT", "BTC")
            .replace("XX", "")
            .replace("Z", "")
            .replace("X", "")
        )
        if len(normalized) >= 6:
            return f"{normalized[:-3]}-{normalized[-3:]}"
        return pair

    def _sign(self, path: str, data: dict[str, str]) -> str:
        post_data = urllib.parse.urlencode(data)
        encoded = (data["nonce"] + post_data).encode()
        message = path.encode() + hashlib.sha256(encoded).digest()
        signature = hmac.new(self.api_secret, message, hashlib.sha512).digest()
        return base64.b64encode(signature).decode()

    async def fetch_recent_fills(self, symbol: str, since: datetime) -> list[NormalizedFill]:
        path = "/0/private/TradesHistory"
        nonce = str(int(time.time() * 1000))
        data = {"nonce": nonce, "trades": "true"}
        headers = {
            "API-Key": self.api_key,
            "API-Sign": self._sign(path, data),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        resp = await self._client.post(f"{self.base_url}{path}", data=data, headers=headers)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("error"):
            raise ValueError(f"Kraken API error: {payload['error']}")

        trades = payload.get("result", {}).get("trades", {})
        fills: list[NormalizedFill] = []
        for trade_id, row in trades.items():
            pair = row.get("pair", "")
            normalized_symbol = self._to_normalized_symbol(pair)
            if normalized_symbol != symbol:
                continue
            ts = datetime.fromtimestamp(float(row["time"]), tz=timezone.utc)
            if ts < since:
                continue
            fills.append(
                NormalizedFill(
                    exchange="kraken",
                    exchange_event_id=trade_id,
                    symbol=normalized_symbol,
                    side=row["type"],
                    quantity=Decimal(row["vol"]),
                    price=Decimal(row["price"]),
                    fee=Decimal(row.get("fee", "0")),
                    fee_currency=normalized_symbol.split("-")[-1] if "-" in normalized_symbol else "USD",
                    exchange_timestamp=ts,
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
        path = "/0/private/Balance"
        nonce = str(int(time.time() * 1000))
        data = {"nonce": nonce}
        headers = {
            "API-Key": self.api_key,
            "API-Sign": self._sign(path, data),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        resp = await self._client.post(f"{self.base_url}{path}", data=data, headers=headers)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("error"):
            raise ValueError(f"Kraken API error: {payload['error']}")
        balances = payload.get("result", {})
        return Decimal(str(balances.get(asset, "0")))
