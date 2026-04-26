from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import case, func, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.core.auth import require_any_key, require_operator
from app.core.config import settings
from app.core.pagination import decode_cursor, encode_cursor
from app.db.session import get_db
from app.models.entities import Alert, ExchangeEvent, IntentEvent, Reconciliation
from app.schemas.api import AlertOut, IntentCreate, PaginatedResponse
from app.services.discord import DiscordNotifier
from app.services.event_stream import EventBroadcaster
from app.services.exchange_runtime import ExchangeSupervisor
from app.services.matcher import MatcherService

router = APIRouter()
matcher = MatcherService()
broadcaster = EventBroadcaster()
exchange_supervisor: ExchangeSupervisor | None = None
discord_notifier: DiscordNotifier | None = None
scheduler_ref: AsyncIOScheduler | None = None


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready")
async def ready(db: AsyncSession = Depends(get_db)) -> dict:
    await db.execute(text("SELECT 1"))
    scheduler_ok = scheduler_ref is not None and scheduler_ref.running
    exchanges_ok = True
    if exchange_supervisor:
        exchanges_ok = all(s.healthy for s in exchange_supervisor.statuses.values())
    if not scheduler_ok:
        raise HTTPException(status_code=503, detail="scheduler not running")
    recent_poll = None
    if exchange_supervisor:
        timestamps = [
            s.last_fill_ingested_at
            for s in exchange_supervisor.statuses.values()
            if s.last_fill_ingested_at
        ]
        recent_poll = max(timestamps) if timestamps else None
    stale_poll = (
        recent_poll is None
        or recent_poll
        < datetime.now(timezone.utc) - timedelta(seconds=settings.poll_stale_after_seconds)
    )
    if not exchanges_ok or stale_poll:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "degraded",
                "db": "up",
                "scheduler": "running" if scheduler_ok else "stopped",
                "exchanges": "healthy" if exchanges_ok else "degraded",
                "last_poll_age_s": (
                    int((datetime.now(timezone.utc) - recent_poll).total_seconds()) if recent_poll else None
                ),
            },
        )
    return {
        "status": "ready",
        "db": "up",
        "scheduler": "running",
        "exchanges": "healthy",
        "last_poll_age_s": int((datetime.now(timezone.utc) - recent_poll).total_seconds()) if recent_poll else None,
    }


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Intents
# ---------------------------------------------------------------------------

@router.post("/intents", dependencies=[Depends(require_operator)])
async def create_intent(payload: IntentCreate, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    exists = await db.scalar(select(IntentEvent).where(IntentEvent.intent_id == payload.intent_id))
    if exists:
        raise HTTPException(status_code=409, detail="intent_id already exists")

    payload_data = payload.model_dump()
    payload_data["metadata_json"] = payload_data.pop("metadata")
    db.add(IntentEvent(**payload_data))
    await db.commit()
    return {"status": "accepted"}


# ---------------------------------------------------------------------------
# Reconciliation
# ---------------------------------------------------------------------------

@router.post("/reconcile/run", dependencies=[Depends(require_operator)])
async def reconcile_run(db: AsyncSession = Depends(get_db)) -> dict[str, int]:
    count = await matcher.run(db)

    # Deliver new alerts inline for manual runs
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

    return {"processed_intents": count}


@router.get("/reconciliations", dependencies=[Depends(require_any_key)])
async def list_reconciliations(
    status: str | None = None,
    symbol: str | None = None,
    cursor: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse:
    query = (
        select(Reconciliation, IntentEvent.symbol)
        .join(IntentEvent, IntentEvent.intent_id == Reconciliation.intent_id)
        .order_by(Reconciliation.reconciled_at.desc(), Reconciliation.id.desc())
        .limit(limit + 1)
    )
    if status:
        query = query.where(Reconciliation.status == status)
    if symbol:
        query = query.where(IntentEvent.symbol == symbol)
    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            tuple_(Reconciliation.reconciled_at, Reconciliation.id) < tuple_(cursor_ts, cursor_id)
        )

    rows = (await db.execute(query)).all()
    has_more = len(rows) > limit
    rows = rows[:limit]

    items = [
        {
            "id": rec.id,
            "intent_id": rec.intent_id,
            "symbol": sym,
            "status": rec.status,
            "flags": rec.flags,
            "matched_quantity": str(rec.matched_quantity) if rec.matched_quantity else None,
            "matched_avg_price": str(rec.matched_avg_price) if rec.matched_avg_price else None,
            "discrepancy_bps": rec.discrepancy_bps,
            "reconciled_at": rec.reconciled_at.isoformat() if rec.reconciled_at else None,
        }
        for rec, sym in rows
    ]
    next_cursor = None
    if has_more and rows:
        last_rec = rows[-1][0]
        next_cursor = encode_cursor(last_rec.reconciled_at, last_rec.id)

    return PaginatedResponse(items=items, next_cursor=next_cursor, has_more=has_more)


@router.get("/reconciliations/{reconciliation_id}", dependencies=[Depends(require_any_key)])
async def get_reconciliation(reconciliation_id: int, db: AsyncSession = Depends(get_db)) -> dict:
    row = await db.scalar(select(Reconciliation).where(Reconciliation.id == reconciliation_id))
    if not row:
        raise HTTPException(status_code=404, detail="reconciliation not found")
    return {
        "id": row.id,
        "intent_id": row.intent_id,
        "status": row.status,
        "matched_event_ids": row.matched_event_ids,
        "matched_quantity": str(row.matched_quantity) if row.matched_quantity else None,
        "matched_avg_price": str(row.matched_avg_price) if row.matched_avg_price else None,
        "discrepancy_bps": row.discrepancy_bps,
        "flags": row.flags,
        "notes": row.notes,
    }


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------

@router.get("/alerts", dependencies=[Depends(require_any_key)])
async def list_alerts(
    severity: str | None = None,
    category: str | None = None,
    cursor: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse:
    query = (
        select(Alert)
        .order_by(Alert.created_at.desc(), Alert.id.desc())
        .limit(limit + 1)
    )
    if severity:
        query = query.where(Alert.severity == severity)
    if category:
        query = query.where(Alert.category == category)
    if cursor:
        cursor_ts, cursor_id = decode_cursor(cursor)
        query = query.where(
            tuple_(Alert.created_at, Alert.id) < tuple_(cursor_ts, cursor_id)
        )

    rows = list((await db.execute(query)).scalars().all())
    has_more = len(rows) > limit
    rows = rows[:limit]

    items = [
        {
            "id": a.id,
            "intent_id": a.intent_id,
            "category": a.category,
            "severity": a.severity,
            "message": a.message,
            "delivered": a.delivered,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]
    next_cursor = None
    if has_more and rows:
        last = rows[-1]
        next_cursor = encode_cursor(last.created_at, last.id)

    return PaginatedResponse(items=items, next_cursor=next_cursor, has_more=has_more)


@router.get("/alerts/{alert_id}", dependencies=[Depends(require_any_key)], response_model=AlertOut)
async def get_alert(alert_id: int, db: AsyncSession = Depends(get_db)) -> Alert:
    row = await db.scalar(select(Alert).where(Alert.id == alert_id))
    if not row:
        raise HTTPException(status_code=404, detail="alert not found")
    return row


# ---------------------------------------------------------------------------
# Positions
# ---------------------------------------------------------------------------

@router.get("/positions", dependencies=[Depends(require_any_key)])
async def positions(db: AsyncSession = Depends(get_db)) -> list[dict]:
    q = select(
        ExchangeEvent.symbol,
        ExchangeEvent.exchange,
        func.sum(case((ExchangeEvent.side == "buy", ExchangeEvent.quantity), else_=-ExchangeEvent.quantity)),
    ).where(ExchangeEvent.event_type == "fill").group_by(ExchangeEvent.symbol, ExchangeEvent.exchange)
    rows = (await db.execute(q)).all()
    return [
        {"symbol": symbol, "exchange": exchange, "net_quantity": str(net_qty or 0)}
        for symbol, exchange, net_qty in rows
    ]


@router.get("/positions/consolidated", dependencies=[Depends(require_any_key)])
async def consolidated_positions(db: AsyncSession = Depends(get_db)) -> list[dict]:
    q = select(
        ExchangeEvent.symbol,
        func.sum(case((ExchangeEvent.side == "buy", ExchangeEvent.quantity), else_=-ExchangeEvent.quantity)).label(
            "net_qty"
        ),
    ).where(ExchangeEvent.event_type == "fill").group_by(ExchangeEvent.symbol)
    rows = (await db.execute(q)).all()
    return [{"symbol": symbol, "net_quantity": str(net_qty or 0)} for symbol, net_qty in rows]


# ---------------------------------------------------------------------------
# Exchange status
# ---------------------------------------------------------------------------

@router.get("/exchanges/status", dependencies=[Depends(require_any_key)])
async def exchanges_status() -> list[dict]:
    if not exchange_supervisor:
        return []
    return [
        {
            "exchange": s.exchange,
            "healthy": s.healthy,
            "reconnects": s.reconnects,
            "last_error": s.last_error,
            "last_fill_ingested_at": s.last_fill_ingested_at,
            "rate_limit_state": s.rate_limit_state,
        }
        for s in exchange_supervisor.statuses.values()
    ]


# ---------------------------------------------------------------------------
# SSE stream
# ---------------------------------------------------------------------------

@router.get("/stream/overview")
async def stream_overview() -> StreamingResponse:
    async def gen():
        async for payload in broadcaster.subscribe():
            yield f"data: {payload}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
