from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "reconciliation-engine"
    app_env: str = "dev"
    run_migrations_on_startup: bool = False
    database_url: str = "postgresql+asyncpg://recon:recon@localhost:5432/recon"

    # Matcher tuning
    matcher_quantity_tolerance: float = 0.00001
    matcher_fill_window_minutes: int = 5
    matcher_leading_skew_seconds: int = 5
    matcher_recency_hours: int = 24
    price_slippage_bps_threshold: int = 50

    # Scheduler
    reconcile_interval_seconds: int = 30

    # Polling
    poll_symbols: str = "BTC-USDT,ETH-USDT"
    poll_interval_seconds: int = 5
    poll_stale_after_seconds: int = 300
    shutdown_timeout_seconds: int = 20
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout_seconds: int = 30
    db_connect_timeout_seconds: int = 10
    db_require_ssl: bool = False

    # CORS
    cors_allowed_origins: str = "http://localhost:3000"

    # Auth
    operator_api_key: str = "changeme-operator"
    readonly_api_key: str = "changeme-readonly"

    # Binance
    binance_enabled: bool = True
    binance_testnet: bool = True
    binance_api_key: str | None = None
    binance_api_secret: str | None = None

    # Coinbase
    coinbase_enabled: bool = False
    coinbase_sandbox: bool = True
    coinbase_api_key: str | None = None
    coinbase_api_secret: str | None = None
    coinbase_passphrase: str | None = None

    # Kraken
    kraken_enabled: bool = False
    kraken_sandbox: bool = False
    kraken_api_key: str | None = None
    kraken_api_secret: str | None = None

    # Discord
    discord_webhook_url: str | None = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
