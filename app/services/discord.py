import structlog
import httpx
from app.adapters.resilience import CircuitBreaker
from app.models.entities import Alert

logger = structlog.get_logger()

SEVERITY_COLORS = {
    "critical": 0xFF0000,
    "warning": 0xFFA500,
    "info": 0x3498DB,
}


class DiscordNotifier:
    def __init__(self, webhook_url: str, breaker: CircuitBreaker | None = None) -> None:
        self.webhook_url = webhook_url
        self.breaker = breaker or CircuitBreaker()
        self._client = httpx.AsyncClient(timeout=5.0)

    async def close(self) -> None:
        await self._client.aclose()

    def _format_embed(self, alert: Alert) -> dict:
        color = SEVERITY_COLORS.get(alert.severity, 0x95A5A6)
        fields = [
            {"name": "Category", "value": alert.category, "inline": True},
            {"name": "Severity", "value": alert.severity.upper(), "inline": True},
        ]
        if alert.intent_id:
            fields.append({"name": "Intent ID", "value": f"`{alert.intent_id}`", "inline": False})
        return {
            "title": f"Alert: {alert.category}",
            "description": alert.message,
            "color": color,
            "fields": fields,
            "timestamp": alert.created_at.isoformat() if alert.created_at else None,
        }

    async def send(self, alert: Alert) -> bool:
        if not self.breaker.can_execute():
            logger.warning("discord_webhook_circuit_open", alert_id=alert.id)
            return False

        embed = self._format_embed(alert)
        try:
            resp = await self._client.post(self.webhook_url, json={"embeds": [embed]})
            resp.raise_for_status()
            self.breaker.on_success()
            logger.info("discord_alert_delivered", alert_id=alert.id)
            return True
        except Exception as e:
            self.breaker.on_failure()
            logger.error("discord_webhook_failed", error=str(e), alert_id=alert.id)
            return False
