from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.models.entities import Alert, ExchangeEvent, IntentEvent, Reconciliation


class MatcherService:
    async def run(self, db: AsyncSession) -> int:
        # Uses idx_intent_status_timestamp; expected p99 < 50ms at 10M rows.
        # Recency window bounds the scan; older unmatched intents are
        # considered "stale" and require manual operator intervention.
        recency_cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.matcher_recency_hours)
        q = (
            select(IntentEvent)
            .where(IntentEvent.status.in_(["pending", "partial"]))
            .where(IntentEvent.intent_timestamp > recency_cutoff)
            .order_by(IntentEvent.intent_timestamp)
        )
        intents = (await db.execute(q)).scalars().all()
        for intent in intents:
            await self._reconcile_intent(db, intent)
        await self._detect_orphan_fills(db, recency_cutoff)
        await db.commit()
        return len(intents)

    async def _reconcile_intent(self, db: AsyncSession, intent: IntentEvent) -> None:
        start = intent.intent_timestamp - timedelta(seconds=settings.matcher_leading_skew_seconds)
        end = intent.intent_timestamp + timedelta(minutes=settings.matcher_fill_window_minutes)

        # Uses idx_fill_symbol_side covering (symbol, side, exchange_timestamp).
        fill_q = (
            select(ExchangeEvent)
            .where(ExchangeEvent.exchange == intent.target_exchange)
            .where(ExchangeEvent.event_type == "fill")
            .where(ExchangeEvent.symbol == intent.symbol)
            .where(ExchangeEvent.side == intent.side)
            .where(ExchangeEvent.exchange_timestamp >= start)
            .where(ExchangeEvent.exchange_timestamp <= end)
        )
        fills = (await db.execute(fill_q)).scalars().all()

        flags: list[str] = []
        status = "unmatched"
        matched_qty = Decimal("0")
        matched_avg = None
        discrepancy_bps = None

        if fills:
            qty_sum = sum((f.quantity or Decimal("0")) for f in fills)
            notional = sum((f.quantity or Decimal("0")) * (f.price or Decimal("0")) for f in fills)
            matched_qty = qty_sum
            matched_avg = (notional / qty_sum) if qty_sum > 0 else None

            low = intent.intended_quantity * Decimal("0.95")
            high = intent.intended_quantity * Decimal("1.05")

            if low <= qty_sum <= high:
                status = "matched"
            elif qty_sum < low:
                status = "partial"
                flags.append("size_mismatch")
            else:
                status = "flagged"
                flags.extend(["size_mismatch", "duplicate_fill"])

            if intent.intended_price and matched_avg:
                discrepancy = (abs(matched_avg - intent.intended_price) / intent.intended_price) * Decimal(
                    "10000"
                )
                discrepancy_bps = int(discrepancy)
                if discrepancy_bps > settings.price_slippage_bps_threshold:
                    flags.append("price_slippage")
                    if status == "matched":
                        status = "flagged"
        else:
            flags.append("missing_fills")

        # Update intent status to reflect reconciliation outcome
        intent.status = status

        existing = await db.scalar(select(Reconciliation).where(Reconciliation.intent_id == intent.intent_id))
        if existing:
            existing.status = status
            existing.matched_event_ids = [f.id for f in fills]
            existing.matched_quantity = matched_qty if fills else None
            existing.matched_avg_price = matched_avg
            existing.discrepancy_bps = discrepancy_bps
            existing.flags = flags
        else:
            db.add(
                Reconciliation(
                    intent_id=intent.intent_id,
                    status=status,
                    matched_event_ids=[f.id for f in fills],
                    matched_quantity=matched_qty if fills else None,
                    matched_avg_price=matched_avg,
                    discrepancy_bps=discrepancy_bps,
                    flags=flags,
                )
            )

        if status in {"flagged", "unmatched"} or flags:
            existing_alert = await db.scalar(
                select(Alert).where(
                    Alert.intent_id == intent.intent_id,
                    Alert.category == (flags[0] if flags else "reconciliation_issue"),
                )
            )
            if not existing_alert:
                db.add(
                    Alert(
                        intent_id=intent.intent_id,
                        category=flags[0] if flags else "reconciliation_issue",
                        severity="critical" if status == "flagged" else "warning",
                        message=f"Intent {intent.intent_id} reconciled as {status}",
                    )
                )

    async def _detect_orphan_fills(self, db: AsyncSession, recency_cutoff: datetime) -> None:
        # Only scan recent fills to avoid full-table scan
        fill_q = select(ExchangeEvent.id).where(ExchangeEvent.exchange_timestamp > recency_cutoff)
        fill_ids = [row[0] for row in (await db.execute(fill_q)).all()]
        matched_ids: set[int] = set()
        recs = (await db.execute(select(Reconciliation.matched_event_ids))).all()
        for row in recs:
            matched_ids.update(row[0] or [])

        orphan_ids = [fill_id for fill_id in fill_ids if fill_id not in matched_ids]
        for orphan_id in orphan_ids:
            existing_alert = await db.scalar(
                select(Alert).where(
                    Alert.intent_id.is_(None),
                    Alert.category == "orphan_fill",
                    Alert.message == f"Unmatched fill event detected: {orphan_id}",
                )
            )
            if existing_alert:
                continue
            db.add(
                Alert(
                    intent_id=None,
                    category="orphan_fill",
                    severity="warning",
                    message=f"Unmatched fill event detected: {orphan_id}",
                )
            )
