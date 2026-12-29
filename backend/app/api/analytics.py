from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.agent import Agent
from app.models.plugin import ApprovalRequest
from app.models.provider import ProviderConnection, UsageRecord
from app.models.task import Task
from app.models.user import AuditLog, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("/overview")
async def get_overview(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    total_agents = (await db.execute(select(func.count(Agent.id)).where(Agent.user_id == user.id))).scalar() or 0
    active_agents = (await db.execute(select(func.count(Agent.id)).where(Agent.user_id == user.id, Agent.is_active.is_(True)))).scalar() or 0
    completed_tasks = (await db.execute(select(func.count(Task.id)).where(Task.user_id == user.id, Task.status == "completed"))).scalar() or 0
    in_progress_tasks = (
        await db.execute(
            select(func.count(Task.id)).where(
                Task.user_id == user.id,
                Task.status.in_(["pending", "analyzing", "planning", "running", "reviewing", "synthesizing", "awaiting_approval"]),
            )
        )
    ).scalar() or 0
    failed_tasks = (await db.execute(select(func.count(Task.id)).where(Task.user_id == user.id, Task.status == "failed"))).scalar() or 0
    pending_approvals = (await db.execute(select(func.count(ApprovalRequest.id)).where(ApprovalRequest.user_id == user.id, ApprovalRequest.status == "pending"))).scalar() or 0

    providers_rows = list((await db.execute(select(ProviderConnection).where(ProviderConnection.user_id == user.id))).scalars().all())
    connected_providers = sum(1 for p in providers_rows if p.status in {"configured", "verified"})
    verified_providers = sum(1 for p in providers_rows if p.status == "verified")

    usage_rows = list((await db.execute(select(UsageRecord).where(UsageRecord.user_id == user.id))).scalars().all())
    total_tokens = sum(u.total_tokens for u in usage_rows)
    total_cost = round(sum(u.estimated_cost_usd for u in usage_rows), 6)
    avg_latency = int(sum(u.latency_ms for u in usage_rows) / len(usage_rows)) if usage_rows else 0
    success_rate = round((sum(1 for u in usage_rows if u.success) / len(usage_rows)) * 100, 1) if usage_rows else 100.0

    # Breakdowns
    by_provider: dict[str, dict] = defaultdict(lambda: {"provider": "", "tokens": 0, "cost": 0.0, "calls": 0, "avg_latency_ms": 0, "_lat_sum": 0})
    by_model: dict[str, dict] = defaultdict(lambda: {"model": "", "provider": "", "tokens": 0, "cost": 0.0, "calls": 0, "success": 0})
    by_day: dict[str, dict] = {}
    today = datetime.now(timezone.utc).date()
    for i in range(13, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        by_day[d] = {"date": d[5:], "tokens": 0, "cost": 0.0, "calls": 0}

    for u in usage_rows:
        bp = by_provider[u.provider_id]
        bp["provider"] = u.provider_id
        bp["tokens"] += u.total_tokens
        bp["cost"] = round(bp["cost"] + u.estimated_cost_usd, 6)
        bp["calls"] += 1
        bp["_lat_sum"] += u.latency_ms

        bm = by_model[f"{u.provider_id}:{u.model}"]
        bm["model"] = u.model
        bm["provider"] = u.provider_id
        bm["tokens"] += u.total_tokens
        bm["cost"] = round(bm["cost"] + u.estimated_cost_usd, 6)
        bm["calls"] += 1
        bm["success"] += 1 if u.success else 0

        day_key = u.created_at.date().isoformat() if u.created_at else today.isoformat()
        if day_key in by_day:
            by_day[day_key]["tokens"] += u.total_tokens
            by_day[day_key]["cost"] = round(by_day[day_key]["cost"] + u.estimated_cost_usd, 6)
            by_day[day_key]["calls"] += 1

    provider_list = []
    for bp in by_provider.values():
        bp["avg_latency_ms"] = int(bp["_lat_sum"] / bp["calls"]) if bp["calls"] else 0
        bp.pop("_lat_sum", None)
        provider_list.append(bp)

    recent_tasks = list((await db.execute(select(Task).where(Task.user_id == user.id).order_by(Task.created_at.desc()).limit(6))).scalars().all())
    agents = list((await db.execute(select(Agent).where(Agent.user_id == user.id).order_by(Agent.total_runs.desc()).limit(10))).scalars().all())

    return {
        "kpis": {
            "total_agents": total_agents,
            "active_agents": active_agents,
            "completed_tasks": completed_tasks,
            "in_progress_tasks": in_progress_tasks,
            "failed_tasks": failed_tasks,
            "connected_providers": connected_providers,
            "verified_providers": verified_providers,
            "total_tokens": total_tokens,
            "total_cost_usd": total_cost,
            "avg_latency_ms": avg_latency,
            "success_rate": success_rate,
            "pending_approvals": pending_approvals,
            "api_calls": len(usage_rows),
        },
        "timeseries": list(by_day.values()),
        "by_provider": sorted(provider_list, key=lambda x: x["tokens"], reverse=True),
        "by_model": sorted(by_model.values(), key=lambda x: x["tokens"], reverse=True),
        "agent_performance": [
            {
                "id": a.id,
                "name": a.name,
                "role": a.role,
                "total_runs": a.total_runs,
                "successful_runs": a.successful_runs,
                "success_rate": round((a.successful_runs / a.total_runs) * 100, 1) if a.total_runs else 0.0,
            }
            for a in agents
        ],
        "recent_tasks": [
            {
                "id": t.id,
                "title": t.title,
                "resolved_mode": t.resolved_mode,
                "status": t.status,
                "total_tokens": t.total_tokens,
                "estimated_cost_usd": t.estimated_cost_usd,
                "duration_ms": t.duration_ms,
                "created_at": t.created_at,
            }
            for t in recent_tasks
        ],
    }


@router.get("/audit-logs")
async def get_audit_logs(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = list((await db.execute(select(AuditLog).where(AuditLog.user_id == user.id).order_by(AuditLog.created_at.desc()).limit(100))).scalars().all())
    return {
        "logs": [
            {
                "id": l.id,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "severity": l.severity,
                "details": l.details,
                "created_at": l.created_at,
            }
            for l in rows
        ]
    }
