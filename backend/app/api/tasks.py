from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, log_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.models.task import Task
from app.models.user import User
from app.orchestration.engine import request_cancel, schedule_task

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskCreateRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=20000)
    title: Optional[str] = None
    mode: str = "auto"  # auto | solo | parallel | collaborative | debate | hierarchical
    model_preference: str = "auto"  # auto | fast | balanced | quality | local
    override_provider_id: Optional[str] = None
    override_model: Optional[str] = None
    assigned_agent_ids: List[str] = Field(default_factory=list)
    attachments: List[dict] = Field(default_factory=list)
    budget_limit_usd: float = Field(default=2.50, ge=0.05, le=100.0)
    deadline_seconds: int = Field(default=300, ge=30, le=1800)
    project_id: Optional[str] = None


def _summary(t: Task) -> dict:
    return {
        "id": t.id,
        "project_id": t.project_id,
        "title": t.title,
        "prompt": t.prompt,
        "mode": t.mode,
        "resolved_mode": t.resolved_mode,
        "status": t.status,
        "model_preference": t.model_preference,
        "budget_limit_usd": t.budget_limit_usd,
        "deadline_seconds": t.deadline_seconds,
        "total_tokens": t.total_tokens,
        "estimated_cost_usd": t.estimated_cost_usd,
        "duration_ms": t.duration_ms,
        "retry_count": t.retry_count,
        "error_message": t.error_message,
        "is_real_execution": t.is_real_execution,
        "created_at": t.created_at,
        "started_at": t.started_at,
        "completed_at": t.completed_at,
    }


def _detail(t: Task) -> dict:
    d = _summary(t)
    d.update(
        {
            "assigned_agent_ids": t.assigned_agent_ids,
            "override_provider_id": t.override_provider_id,
            "override_model": t.override_model,
            "attachments": t.attachments,
            "execution_plan": t.execution_plan,
            "confidence_map": t.confidence_map,
            "final_output": t.final_output,
            "subtasks": [
                {
                    "id": s.id,
                    "agent_id": s.agent_id,
                    "agent_name": s.agent_name,
                    "agent_role": s.agent_role,
                    "title": s.title,
                    "instructions": s.instructions,
                    "stage": s.stage,
                    "order_index": s.order_index,
                    "status": s.status,
                    "provider_id": s.provider_id,
                    "model": s.model,
                    "routing_reason": s.routing_reason,
                    "output": s.output,
                    "tool_calls": s.tool_calls,
                    "error_message": s.error_message,
                    "prompt_tokens": s.prompt_tokens,
                    "completion_tokens": s.completion_tokens,
                    "estimated_cost_usd": s.estimated_cost_usd,
                    "latency_ms": s.latency_ms,
                    "retries": s.retries,
                    "created_at": s.created_at,
                    "completed_at": s.completed_at,
                }
                for s in t.subtasks
            ],
            "messages": [
                {
                    "id": m.id,
                    "subtask_id": m.subtask_id,
                    "sender": m.sender,
                    "recipient": m.recipient,
                    "message_type": m.message_type,
                    "content": m.content,
                    "meta": m.meta,
                    "created_at": m.created_at,
                }
                for m in t.messages
            ],
            "events": [
                {
                    "id": e.id,
                    "subtask_id": e.subtask_id,
                    "event_type": e.event_type,
                    "level": e.level,
                    "message": e.message,
                    "payload": e.payload,
                    "created_at": e.created_at,
                }
                for e in t.events
            ],
        }
    )
    return d


@router.post("/upload")
async def upload_attachment(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
) -> dict:
    settings = get_settings()
    allowed_ext = {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".pdf", ".html", ".log", ".py", ".ts", ".js"}
    orig_name = Path(file.filename or "upload.txt").name
    ext = Path(orig_name).suffix.lower()
    if ext not in allowed_ext:
        raise HTTPException(status_code=400, detail=f"File type '{ext}' is not supported. Allowed: {', '.join(sorted(allowed_ext))}")

    data = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds max upload limit ({settings.max_upload_mb} MB).")

    user_dir = Path(settings.upload_dir) / user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:10]}_{orig_name}"
    (user_dir / stored_name).write_bytes(data)
    return {"filename": orig_name, "stored_name": stored_name, "size_bytes": len(data), "content_type": file.content_type}


@router.get("")
async def list_tasks(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=40, le=200),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    stmt = select(Task).where(Task.user_id == user.id)
    if status_filter:
        stmt = stmt.where(Task.status == status_filter)
    rows = list((await db.execute(stmt.order_by(Task.created_at.desc()).limit(limit))).scalars().all())
    return {"tasks": [_summary(t) for t in rows]}


@router.post("", status_code=201)
async def create_task(
    payload: TaskCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    valid_modes = {"auto", "solo", "parallel", "collaborative", "debate", "hierarchical"}
    mode = payload.mode if payload.mode in valid_modes else "auto"
    title = (payload.title or payload.prompt.strip().splitlines()[0])[:90]
    task = Task(
        user_id=user.id,
        project_id=payload.project_id,
        title=title,
        prompt=payload.prompt.strip(),
        mode=mode,
        resolved_mode=mode if mode != "auto" else "solo",
        status="pending",
        model_preference=payload.model_preference,
        override_provider_id=payload.override_provider_id or None,
        override_model=payload.override_model or None,
        assigned_agent_ids=payload.assigned_agent_ids,
        attachments=payload.attachments,
        budget_limit_usd=payload.budget_limit_usd,
        deadline_seconds=payload.deadline_seconds,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    await log_audit(db, user.id, "task.created", "task", task.id, task.project_id, details={"mode": mode, "budget": payload.budget_limit_usd})

    schedule_task(task.id)
    return _summary(task)


@router.get("/{task_id}")
async def get_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    task = (
        await db.execute(
            select(Task)
            .where(Task.id == task_id, Task.user_id == user.id)
            .options(selectinload(Task.subtasks), selectinload(Task.messages), selectinload(Task.events))
        )
    ).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    return _detail(task)


@router.post("/{task_id}/cancel")
async def cancel_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    task = (await db.execute(select(Task).where(Task.id == task_id, Task.user_id == user.id))).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    request_cancel(task.id)
    if task.status not in {"completed", "failed", "cancelled"}:
        task.status = "cancelled"
        await db.commit()
    await log_audit(db, user.id, "task.cancelled", "task", task.id, severity="warning")
    return {"ok": True, "status": task.status}


@router.post("/{task_id}/retry", status_code=201)
async def retry_task(
    task_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    orig = (await db.execute(select(Task).where(Task.id == task_id, Task.user_id == user.id))).scalar_one_or_none()
    if not orig:
        raise HTTPException(status_code=404, detail="Task not found.")
    clone = Task(
        user_id=user.id,
        project_id=orig.project_id,
        title=orig.title,
        prompt=orig.prompt,
        mode=orig.mode,
        resolved_mode=orig.mode if orig.mode != "auto" else "solo",
        status="pending",
        model_preference=orig.model_preference,
        override_provider_id=orig.override_provider_id,
        override_model=orig.override_model,
        assigned_agent_ids=orig.assigned_agent_ids,
        attachments=orig.attachments,
        budget_limit_usd=orig.budget_limit_usd,
        deadline_seconds=orig.deadline_seconds,
    )
    db.add(clone)
    await db.commit()
    await db.refresh(clone)
    schedule_task(clone.id)
    return _summary(clone)


@router.get("/{task_id}/export")
async def export_task(
    task_id: str,
    fmt: str = Query(default="markdown", alias="format"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = (
        await db.execute(
            select(Task)
            .where(Task.id == task_id, Task.user_id == user.id)
            .options(selectinload(Task.subtasks), selectinload(Task.messages), selectinload(Task.events))
        )
    ).scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found.")
    if fmt == "json":
        return PlainTextResponse(json.dumps(_detail(task), indent=2, default=str), media_type="application/json")
    lines = [
        f"# {task.title}",
        "",
        f"- **Mode:** {task.resolved_mode} (requested: {task.mode})",
        f"- **Status:** {task.status}",
        f"- **Tokens:** {task.total_tokens:,}",
        f"- **Estimated Cost:** ${task.estimated_cost_usd:.5f}",
        f"- **Duration:** {task.duration_ms / 1000:.1f}s",
        "",
        "## Original Task",
        task.prompt,
        "",
        "## Final Deliverable",
        task.final_output or "_No output generated yet._",
        "",
        "## Agent Subtasks",
    ]
    for s in task.subtasks:
        lines.extend([
            f"### {s.agent_name} — {s.title} (`{s.provider_id}:{s.model}`)",
            f"- Status: {s.status} | Tokens: {s.prompt_tokens + s.completion_tokens} | Cost: ${s.estimated_cost_usd:.5f}",
            "",
            s.output or s.error_message or "",
            "",
        ])
    return PlainTextResponse("\n".join(lines), media_type="text/markdown")
