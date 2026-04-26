import asyncio
import uuid
from contextlib import asynccontextmanager

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

from app.api.routes import reconciliation as reconciliation_module
from app.core.config import settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal, engine
from app.services.discord import DiscordNotifier
from app.services.exchange_runtime import ExchangeSupervisor
from app.services.matcher import MatcherService
from app.services.scheduler import run_scheduled_reconciliation

logger = structlog.get_logger()

intents_ingested_total = Counter(
    "recon_intents_ingested_total", "Total ingested intents", ["symbol"]
)
fills_ingested_total = Counter(
    "recon_fills_ingested_total", "Total ingested fills", ["exchange", "symbol"]
)
reconcile_runs_total = Counter(
    "recon_reconcile_runs_total", "Total reconciliation runs", ["result"]
)
reconcile_duration_seconds = Histogram(
    "recon_reconcile_duration_seconds", "Reconciliation run duration in seconds"
)
reconcile_intents_processed = Counter(
    "recon_reconcile_intents_processed_total", "Total intents processed by matcher"
)
alerts_created_total = Counter(
    "recon_alerts_created_total", "Total alerts created", ["category", "severity"]
)

scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()

    if settings.run_migrations_on_startup:
        # Optional for local/dev convenience. In Render/prod, run migrations as a release step.
        from alembic.config import Config as AlembicConfig
        from alembic import command

        alembic_cfg = AlembicConfig("alembic.ini")
        await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    discord = None
    if settings.discord_webhook_url:
        discord = DiscordNotifier(settings.discord_webhook_url)
    reconciliation_module.discord_notifier = discord

    supervisor = ExchangeSupervisor(
        session_factory=SessionLocal, broadcaster=reconciliation_module.broadcaster
    )
    supervisor.configure_default_adapters()
    reconciliation_module.exchange_supervisor = supervisor
    await supervisor.start()

    scheduler.add_job(
        run_scheduled_reconciliation,
        "interval",
        seconds=settings.reconcile_interval_seconds,
        kwargs={
            "session_factory": SessionLocal,
            "discord_notifier": discord,
        },
        id="reconciliation",
        replace_existing=True,
    )
    scheduler.start()
    reconciliation_module.scheduler_ref = scheduler

    yield

    scheduler.shutdown(wait=False)
    await supervisor.stop()
    if discord:
        await discord.close()


app = FastAPI(title="Multi-Exchange Trade Reconciliation Engine", lifespan=lifespan)
allowed_origins = [origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(reconciliation_module.router)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    response = await call_next(request)
    response.headers["x-request-id"] = request_id
    return response


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
