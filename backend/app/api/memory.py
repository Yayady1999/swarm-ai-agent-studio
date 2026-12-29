from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.memory import MemoryEntry
from app.models.user import User
from app.orchestration.memory_service import retrieve_relevant_memories

router = APIRouter(prefix="/api/memory", tags=["memory"])


class MemoryCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=5, max_length=12000)
    scope: str = "project"  # project | agent | task
    project_id: Optional[str] = None
    agent_id: Optional[str] = None
    task_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


def _serialize(m: MemoryEntry, score: Optional[float] = None) -> dict:
    d = {
        "id": m.id,
        "scope": m.scope,
        "project_id": m.project_id,
        "agent_id": m.agent_id,
        "task_id": m.task_id,
        "title": m.title,
        "content": m.content,
        "tags": m.tags,
        "source": m.source,
        "access_count": m.access_count,
        "created_at": m.created_at,
        "updated_at": m.updated_at,
    }
    if score is not None:
        d["similarity"] = score
    return d


@router.get("")
async def list_memories(
    scope: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if q and q.strip():
        matches = await retrieve_relevant_memories(db, user.id, q.strip(), limit=20)
        if scope:
            matches = [(m, s) for m, s in matches if m.scope == scope]
        return {"memories": [_serialize(m, s) for m, s in matches]}
    stmt = select(MemoryEntry).where(MemoryEntry.user_id == user.id)
    if scope:
        stmt = stmt.where(MemoryEntry.scope == scope)
    rows = list((await db.execute(stmt.order_by(MemoryEntry.updated_at.desc()).limit(100))).scalars().all())
    return {"memories": [_serialize(m) for m in rows]}


@router.post("", status_code=201)
async def create_memory(payload: MemoryCreateRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    if payload.scope not in {"project", "agent", "task"}:
        raise HTTPException(status_code=400, detail="scope must be project, agent, or task.")
    entry = MemoryEntry(user_id=user.id, source="manual", **payload.model_dump())
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return _serialize(entry)


@router.delete("/{memory_id}")
async def delete_memory(memory_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    entry = (await db.execute(select(MemoryEntry).where(MemoryEntry.id == memory_id, MemoryEntry.user_id == user.id))).scalar_one_or_none()
    if not entry:
        raise HTTPException(status_code=404, detail="Memory entry not found.")
    await db.delete(entry)
    await db.commit()
    return {"ok": True}
