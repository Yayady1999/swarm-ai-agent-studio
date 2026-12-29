from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, log_audit
from app.core.database import get_db
from app.core.security import decrypt_secret
from app.models.plugin import ApprovalRequest, PluginConnection
from app.models.user import User
from app.models.workflow import Workflow, WorkflowRun
from app.orchestration.workflow_runner import execute_workflow
from app.plugins.executors import execute_plugin_tool

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


class ApprovalDecisionRequest(BaseModel):
    decision: str  # approve | reject
    note: str = ""


@router.get("")
async def list_approvals(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = list(
        (await db.execute(select(ApprovalRequest).where(ApprovalRequest.user_id == user.id).order_by(ApprovalRequest.created_at.desc()).limit(50))).scalars().all()
    )
    return {
        "approvals": [
            {
                "id": a.id,
                "task_id": a.task_id,
                "workflow_run_id": a.workflow_run_id,
                "agent_name": a.agent_name,
                "plugin_id": a.plugin_id,
                "tool_name": a.tool_name,
                "action_summary": a.action_summary,
                "arguments": a.arguments,
                "risk_level": a.risk_level,
                "status": a.status,
                "decision_note": a.decision_note,
                "created_at": a.created_at,
                "resolved_at": a.resolved_at,
            }
            for a in rows
        ]
    }


@router.post("/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    appr = (await db.execute(select(ApprovalRequest).where(ApprovalRequest.id == approval_id, ApprovalRequest.user_id == user.id))).scalar_one_or_none()
    if not appr:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if appr.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval request already resolved as '{appr.status}'.")
    if payload.decision not in {"approve", "reject"}:
        raise HTTPException(status_code=400, detail="Decision must be 'approve' or 'reject'.")

    appr.status = "approved" if payload.decision == "approve" else "rejected"
    appr.decision_note = payload.note.strip()
    appr.resolved_at = datetime.now(timezone.utc)
    await db.commit()
    await log_audit(db, user.id, f"approval.{appr.status}", "approval", appr.id, severity="warning" if appr.status == "approved" else "info")

    extra: Dict = {}
    # If this paused a workflow run, resume or cancel it
    if appr.workflow_run_id:
        run = (await db.execute(select(WorkflowRun).where(WorkflowRun.id == appr.workflow_run_id, WorkflowRun.user_id == user.id))).scalar_one_or_none()
        if run:
            wf = (await db.execute(select(Workflow).where(Workflow.id == run.workflow_id, Workflow.user_id == user.id))).scalar_one_or_none()
            if wf:
                updated_run = await execute_workflow(db, wf, run, user.id)
                extra["workflow_run"] = {"id": updated_run.id, "status": updated_run.status}
    elif appr.status == "approved" and appr.plugin_id not in {"workflow", ""}:
        row = (await db.execute(select(PluginConnection).where(PluginConnection.user_id == user.id, PluginConnection.plugin_id == appr.plugin_id))).scalar_one_or_none()
        cfg = json.loads(decrypt_secret(row.encrypted_config)) if (row and row.encrypted_config) else {}
        try:
            extra["execution"] = await execute_plugin_tool(appr.plugin_id, appr.tool_name, appr.arguments, cfg, row.mcp_endpoint if row else "")
        except Exception as exc:
            extra["execution_error"] = str(exc)

    return {"id": appr.id, "status": appr.status, **extra}
