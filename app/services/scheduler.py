import time
import structlog
from prometheus_client import Counter, Histogram
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from app.models.entities import Alert
from app.services.discord import DiscordNotifier
from app.services.matcher import MatcherService

logger = structlog.get_logger()

reconcile_runs_total = Counter(
    "recon_scheduled_runs_total", "Scheduled reconciliation runs", ["result"]
)
reconcile_duration_seconds = Histogram(
    "recon_scheduled_duration_seconds", "Scheduled reconciliation duration"
)
reconcile_intents_processed = Counter(
    "recon_scheduled_intents_processed_total", "Intents processed in scheduled runs"
)


async def run_scheduled_reconciliation(
    session_factory: async_sessionmaker[AsyncSession],
    discord_notifier: DiscordNotifier | None = None,
) -> None:
    start = time.monotonic()
    try:
        async with session_factory() as db:
            matcher = MatcherService()
            count = await matcher.run(db)
            reconcile_intents_processed.inc(count)

            # Deliver undelivered alerts
            if discord_notifier:
                undelivered = (
                    await db.execute(
                        select(Alert).where(Alert.delivered == False).order_by(Alert.created_at)  # noqa: E712
                    )
                ).scalars().all()
                for alert in undelivered:
                    success = await discord_notifier.send(alert)
                    if success:
                        alert.delivered = True
                await db.commit()

        elapsed = time.monotonic() - start
        reconcile_runs_total.labels(result="success").inc()
        reconcile_duration_seconds.observe(elapsed)
        logger.info("scheduled_reconciliation_complete", intents_processed=count, duration_s=round(elapsed, 3))
    except Exception as exc:
        reconcile_runs_total.labels(result="error").inc()
        logger.error("scheduled_reconciliation_failed", error=str(exc))
