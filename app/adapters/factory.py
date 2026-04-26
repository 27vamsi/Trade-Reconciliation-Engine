from app.adapters.base import ExchangeAdapter
from app.adapters.binance import BinanceAdapter
from app.adapters.coinbase import CoinbaseAdapter
from app.adapters.kraken import KrakenAdapter
from app.adapters.simulated import SimulatedExchangeAdapter
from app.core.config import settings


def build_exchange_adapters() -> dict[str, ExchangeAdapter]:
    adapters: dict[str, ExchangeAdapter] = {}

    if settings.binance_enabled and settings.binance_api_key and settings.binance_api_secret:
        adapters["binance"] = BinanceAdapter(
            api_key=settings.binance_api_key,
            api_secret=settings.binance_api_secret,
            testnet=settings.binance_testnet,
        )
    else:
        adapters["binance"] = SimulatedExchangeAdapter("binance")

    if (
        settings.coinbase_enabled
        and settings.coinbase_api_key
        and settings.coinbase_api_secret
        and settings.coinbase_passphrase
    ):
        adapters["coinbase"] = CoinbaseAdapter(
            api_key=settings.coinbase_api_key,
            api_secret=settings.coinbase_api_secret,
            passphrase=settings.coinbase_passphrase,
            sandbox=settings.coinbase_sandbox,
        )
    else:
        adapters["coinbase"] = SimulatedExchangeAdapter("coinbase")

    if settings.kraken_enabled and settings.kraken_api_key and settings.kraken_api_secret:
        adapters["kraken"] = KrakenAdapter(
            api_key=settings.kraken_api_key,
            api_secret=settings.kraken_api_secret,
            sandbox=settings.kraken_sandbox,
        )
    else:
        adapters["kraken"] = SimulatedExchangeAdapter("kraken")
    return adapters
