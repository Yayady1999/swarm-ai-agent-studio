from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, log_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.agent import Agent
from app.models.plugin import PluginConnection
from app.models.user import Project, User
from app.models.workflow import Workflow
from app.orchestration.templates import AGENT_TEMPLATES
from app.plugins.catalog import PLUGIN_CATALOG

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    default_budget_usd: float = Field(default=2.50, ge=0.05, le=500.0)


async def _bootstrap_user_workspace(db: AsyncSession, user: User) -> Project:
    """Create a default project, starter agents, built-in plugin toggles, and a starter workflow."""
    project = Project(
        owner_id=user.id,
        name="Primary Workspace",
        description="Default isolated workspace for your SWARM agents, tasks, and memory.",
        default_budget_usd=2.50,
        is_default=True,
    )
    db.add(project)
    await db.flush()

    # Seed 3 starter specialist agents so user can immediately orchestrate a swarm after adding a Gemini key
    starter_ids = ("research_analyst", "fact_checker", "content_writer")
    seeded_agents = []
    for tpl in AGENT_TEMPLATES:
        if tpl["template_id"] in starter_ids:
            ag = Agent(
                user_id=user.id,
                project_id=project.id,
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
            db.add(ag)
            seeded_agents.append(ag)
    await db.flush()

    # Enable zero-auth built-in research/data plugins
    for spec in PLUGIN_CATALOG:
        if spec.implementation_status == "builtin_ready" and spec.auth_type == "none":
            db.add(
                PluginConnection(
                    user_id=user.id,
                    plugin_id=spec.plugin_id,
                    name=spec.name,
                    category=spec.category,
                    description=spec.description,
                    is_enabled=True,
                    status="builtin_ready",
                    permissions=spec.permissions,
                )
            )

    # Create a starter reusable multi-agent workflow for the Workflow Builder
    researcher_id = seeded_agents[0].id if seeded_agents else ""
    critic_id = seeded_agents[1].id if len(seeded_agents) > 1 else ""
    writer_id = seeded_agents[2].id if len(seeded_agents) > 2 else ""
    db.add(
        Workflow(
            user_id=user.id,
            project_id=project.id,
            name="Research → Fact-Check → Executive Brief",
            description="Starter multi-agent DAG with a human approval gate before publishing the final brief.",
            nodes=[
                {"id": "n-input", "type": "custom", "position": {"x": 40, "y": 140}, "data": {"label": "Task Input", "nodeType": "input"}},
                {"id": "n-research", "type": "custom", "position": {"x": 270, "y": 140}, "data": {"label": "Research Analyst", "nodeType": "agent", "agentId": researcher_id, "instructions": "Gather facts, structure trade-offs, and compare leading options."}},
                {"id": "n-critic", "type": "custom", "position": {"x": 520, "y": 140}, "data": {"label": "Fact Checker", "nodeType": "agent", "agentId": critic_id, "instructions": "Audit claims, flag unsupported numbers, and note missing evidence."}},
                {"id": "n-approve", "type": "custom", "position": {"x": 770, "y": 140}, "data": {"label": "Human Review Gate", "nodeType": "approval"}},
                {"id": "n-writer", "type": "custom", "position": {"x": 1020, "y": 140}, "data": {"label": "Executive Brief", "nodeType": "agent", "agentId": writer_id, "instructions": "Synthesize the verified analysis into a crisp recommendation report."}},
            ],
            edges=[
                {"id": "e1", "source": "n-input", "target": "n-research", "animated": True},
                {"id": "e2", "source": "n-research", "target": "n-critic", "animated": True},
                {"id": "e3", "source": "n-critic", "target": "n-approve"},
                {"id": "e4", "source": "n-approve", "target": "n-writer"},
            ],
        )
    )
    await db.commit()
    return project


@router.get("/config")
async def auth_config() -> dict:
    s = get_settings()
    return {
        "google_oauth_configured": bool(s.google_client_id and s.google_client_secret),
        "google_oauth_note": (
            "Google Sign-In is configured."
            if (s.google_client_id and s.google_client_secret)
            else "Configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env to enable Google Sign-In."
        ),
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> dict:
    existing = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role="owner",
    )
    db.add(user)
    await db.flush()
    project = await _bootstrap_user_workspace(db, user)
    token = create_access_token(user.id, {"email": user.email})
    await log_audit(db, user.id, "user.registered", "user", user.id, project.id, details={"email": user.email})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
        "default_project_id": project.id,
    }


@router.post("/login")
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> dict:
    user = (await db.execute(select(User).where(User.email == payload.email.lower()))).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token(user.id, {"email": user.email})
    await log_audit(db, user.id, "user.login", "user", user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role},
    }


@router.get("/me")
async def me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    projects = list((await db.execute(select(Project).where(Project.owner_id == user.id).order_by(Project.created_at.asc()))).scalars().all())
    return {
        "user": {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role, "created_at": user.created_at},
        "projects": [
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "default_budget_usd": p.default_budget_usd,
                "is_default": p.is_default,
            }
            for p in projects
        ],
    }


@router.post("/projects", status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    project = Project(
        owner_id=user.id,
        name=payload.name.strip(),
        description=payload.description.strip(),
        default_budget_usd=payload.default_budget_usd,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    await log_audit(db, user.id, "project.created", "project", project.id, project.id, details={"name": project.name})
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "default_budget_usd": project.default_budget_usd,
        "is_default": project.is_default,
    }
