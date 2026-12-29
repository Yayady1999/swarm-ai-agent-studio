from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, log_audit
from app.core.database import get_db
from app.models.agent import Agent
from app.models.user import User
from app.orchestration.templates import AGENT_TEMPLATES

router = APIRouter(prefix="/api/agents", tags=["agents"])


class AgentCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    role: str = "Specialist"
    description: str = ""
    system_prompt: str = Field(min_length=10)
    capabilities: List[str] = Field(default_factory=list)
    provider_id: str = "auto"
    model: str = "auto"
    enabled_plugins: List[str] = Field(default_factory=list)
    reasoning_level: str = "medium"
    temperature: float = Field(default=0.4, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=128, le=16384)
    max_execution_seconds: int = Field(default=90, ge=15, le=600)
    budget_limit_usd: float = Field(default=0.50, ge=0.01, le=50.0)
    memory_scope: str = "project"
    output_format: str = "markdown"
    project_id: Optional[str] = None
    template_id: Optional[str] = None


class AgentUpdateRequest(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    description: Optional[str] = None
    system_prompt: Optional[str] = None
    capabilities: Optional[List[str]] = None
    provider_id: Optional[str] = None
    model: Optional[str] = None
    enabled_plugins: Optional[List[str]] = None
    reasoning_level: Optional[str] = None
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    max_tokens: Optional[int] = Field(default=None, ge=128, le=16384)
    max_execution_seconds: Optional[int] = Field(default=None, ge=15, le=600)
    budget_limit_usd: Optional[float] = Field(default=None, ge=0.01, le=50.0)
    memory_scope: Optional[str] = None
    output_format: Optional[str] = None
    is_active: Optional[bool] = None


def _serialize(a: Agent) -> dict:
    return {
        "id": a.id,
        "project_id": a.project_id,
        "template_id": a.template_id,
        "name": a.name,
        "role": a.role,
        "description": a.description,
        "system_prompt": a.system_prompt,
        "capabilities": a.capabilities,
        "provider_id": a.provider_id,
        "model": a.model,
        "enabled_plugins": a.enabled_plugins,
        "reasoning_level": a.reasoning_level,
        "temperature": a.temperature,
        "max_tokens": a.max_tokens,
        "max_execution_seconds": a.max_execution_seconds,
        "budget_limit_usd": a.budget_limit_usd,
        "memory_scope": a.memory_scope,
        "output_format": a.output_format,
        "is_active": a.is_active,
        "total_runs": a.total_runs,
        "successful_runs": a.successful_runs,
        "created_at": a.created_at,
        "updated_at": a.updated_at,
    }


@router.get("/templates")
async def list_templates() -> dict:
    return {"templates": AGENT_TEMPLATES}


@router.post("/templates/{template_id}/deploy", status_code=201)
async def deploy_template(
    template_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    tpl = next((t for t in AGENT_TEMPLATES if t["template_id"] == template_id), None)
    if not tpl:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found.")
    agent = Agent(
        user_id=user.id,
        template_id=tpl["template_id"],
        name=tpl["name"],
        role=tpl["role"],
        description=tpl["description"],
        system_prompt=tpl["system_prompt"],
        capabilities=tpl["capabilities"],
        provider_id="auto",
        model="auto",
        enabled_plugins=tpl["enabled_plugins"],
        reasoning_level=tpl["reasoning_level"],
        temperature=tpl["temperature"],
        output_format=tpl["output_format"],
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)
    await log_audit(db, user.id, "agent.template_deployed", "agent", agent.id, details={"template_id": template_id})
    return _serialize(agent)


@router.get("")
async def list_agents(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = list((await db.execute(select(Agent).where(Agent.user_id == user.id).order_by(Agent.created_at.desc()))).scalars().all())
    return {"agents": [_serialize(a) for a in rows]}


@router.post("", status_code=201)
async def create_agent(
    payload: AgentCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = Agent(user_id=user.id, **payload.model_dump())
    db.add(agent)
    await db.commit()
    await db.refresh(agent)
    await log_audit(db, user.id, "agent.created", "agent", agent.id, agent.project_id, details={"name": agent.name})
    return _serialize(agent)


@router.patch("/{agent_id}")
async def update_agent(
    agent_id: str,
    payload: AgentUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id, Agent.user_id == user.id))).scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(agent, k, v)
    await db.commit()
    await db.refresh(agent)
    await log_audit(db, user.id, "agent.updated", "agent", agent.id)
    return _serialize(agent)


@router.delete("/{agent_id}")
async def delete_agent(
    agent_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    agent = (await db.execute(select(Agent).where(Agent.id == agent_id, Agent.user_id == user.id))).scalar_one_or_none()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    await db.delete(agent)
    await db.commit()
    await log_audit(db, user.id, "agent.deleted", "agent", agent_id, severity="warning")
    return {"ok": True}
