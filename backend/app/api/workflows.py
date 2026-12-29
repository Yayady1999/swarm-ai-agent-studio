from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, log_audit
from app.core.database import get_db
from app.models.user import User
from app.models.workflow import Workflow, WorkflowRun
from app.orchestration.workflow_runner import execute_workflow

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


class WorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    nodes: List[Dict[str, Any]] = Field(default_factory=list)
    edges: List[Dict[str, Any]] = Field(default_factory=list)
    project_id: Optional[str] = None


class WorkflowUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    nodes: Optional[List[Dict[str, Any]]] = None
    edges: Optional[List[Dict[str, Any]]] = None


class WorkflowRunRequest(BaseModel):
    input_prompt: str = Field(min_length=3, max_length=10000)


@router.get("")
async def list_workflows(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = list((await db.execute(select(Workflow).where(Workflow.user_id == user.id).order_by(Workflow.updated_at.desc()))).scalars().all())
    return {
        "workflows": [
            {
                "id": w.id,
                "name": w.name,
                "description": w.description,
                "nodes": w.nodes,
                "edges": w.edges,
                "version": w.version,
                "last_run_at": w.last_run_at,
                "updated_at": w.updated_at,
            }
            for w in rows
        ]
    }


@router.post("", status_code=201)
async def create_workflow(payload: WorkflowCreateRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    wf = Workflow(user_id=user.id, **payload.model_dump())
    db.add(wf)
    await db.commit()
    await db.refresh(wf)
    await log_audit(db, user.id, "workflow.created", "workflow", wf.id, details={"name": wf.name})
    return {"id": wf.id, "name": wf.name, "description": wf.description, "nodes": wf.nodes, "edges": wf.edges, "version": wf.version}


@router.put("/{workflow_id}")
async def update_workflow(workflow_id: str, payload: WorkflowUpdateRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    wf = (await db.execute(select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == user.id))).scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(wf, k, v)
    wf.version += 1
    await db.commit()
    await db.refresh(wf)
    return {"id": wf.id, "name": wf.name, "description": wf.description, "nodes": wf.nodes, "edges": wf.edges, "version": wf.version}


@router.delete("/{workflow_id}")
async def delete_workflow(workflow_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    wf = (await db.execute(select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == user.id))).scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    await db.delete(wf)
    await db.commit()
    return {"ok": True}


@router.post("/{workflow_id}/run")
async def run_workflow(workflow_id: str, payload: WorkflowRunRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    wf = (await db.execute(select(Workflow).where(Workflow.id == workflow_id, Workflow.user_id == user.id))).scalar_one_or_none()
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found.")
    run = WorkflowRun(workflow_id=wf.id, user_id=user.id, input_prompt=payload.input_prompt, status="pending")
    db.add(run)
    await db.commit()
    await db.refresh(run)
    run = await execute_workflow(db, wf, run, user.id)
    await log_audit(db, user.id, "workflow.executed", "workflow", wf.id, details={"run_id": run.id, "status": run.status})
    return {
        "run_id": run.id,
        "status": run.status,
        "node_results": run.node_results,
        "final_output": run.final_output,
        "error_message": run.error_message,
        "total_tokens": run.total_tokens,
        "estimated_cost_usd": run.estimated_cost_usd,
    }


@router.get("/{workflow_id}/runs")
async def list_workflow_runs(workflow_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = list(
        (await db.execute(select(WorkflowRun).where(WorkflowRun.workflow_id == workflow_id, WorkflowRun.user_id == user.id).order_by(WorkflowRun.started_at.desc()).limit(20))).scalars().all()
    )
    return {
        "runs": [
            {
                "id": r.id,
                "status": r.status,
                "input_prompt": r.input_prompt,
                "final_output": r.final_output,
                "node_results": r.node_results,
                "error_message": r.error_message,
                "total_tokens": r.total_tokens,
                "estimated_cost_usd": r.estimated_cost_usd,
                "started_at": r.started_at,
                "completed_at": r.completed_at,
            }
            for r in rows
        ]
    }
