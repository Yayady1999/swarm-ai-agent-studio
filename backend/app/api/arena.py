from __future__ import annotations

import asyncio
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.task import ArenaRun
from app.models.user import User
from app.orchestration.arena import judge_arena_run, run_arena_comparison

router = APIRouter(prefix="/api/arena", tags=["arena"])


class ArenaTarget(BaseModel):
    provider_id: str
    model: str


class ArenaCreateRequest(BaseModel):
    prompt: str = Field(min_length=5, max_length=12000)
    system_prompt: str = ""
    targets: List[ArenaTarget] = Field(min_length=2, max_length=5)
    project_id: Optional[str] = None


class ArenaVoteRequest(BaseModel):
    winner_result_id: str


def _serialize(run: ArenaRun) -> dict:
    return {
        "id": run.id,
        "prompt": run.prompt,
        "system_prompt": run.system_prompt,
        "status": run.status,
        "winner_result_id": run.winner_result_id,
        "judge_summary": run.judge_summary,
        "judge_provider_model": run.judge_provider_model,
        "created_at": run.created_at,
        "results": [
            {
                "id": r.id,
                "provider_id": r.provider_id,
                "model": r.model,
                "output": r.output,
                "status": r.status,
                "error_message": r.error_message,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "estimated_cost_usd": r.estimated_cost_usd,
                "latency_ms": r.latency_ms,
                "score_overall": r.score_overall,
                "score_accuracy": r.score_accuracy,
                "score_usefulness": r.score_usefulness,
            }
            for r in run.results
        ],
    }


@router.get("")
async def list_arena_runs(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    runs = list(
        (await db.execute(select(ArenaRun).where(ArenaRun.user_id == user.id).options(selectinload(ArenaRun.results)).order_by(ArenaRun.created_at.desc()).limit(25))).scalars().all()
    )
    return {"runs": [_serialize(r) for r in runs]}


@router.post("", status_code=201)
async def create_arena_run(payload: ArenaCreateRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    run = ArenaRun(
        user_id=user.id,
        project_id=payload.project_id,
        prompt=payload.prompt.strip(),
        system_prompt=payload.system_prompt.strip(),
        status="running",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    targets = [(t.provider_id, t.model) for t in payload.targets]
    asyncio.create_task(run_arena_comparison(run.id, user.id, targets))
    return {"id": run.id, "status": run.status}


@router.get("/{run_id}")
async def get_arena_run(run_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    run = (await db.execute(select(ArenaRun).where(ArenaRun.id == run_id, ArenaRun.user_id == user.id).options(selectinload(ArenaRun.results)))).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Arena run not found.")
    return _serialize(run)


@router.post("/{run_id}/vote")
async def vote_arena_winner(run_id: str, payload: ArenaVoteRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    run = (await db.execute(select(ArenaRun).where(ArenaRun.id == run_id, ArenaRun.user_id == user.id).options(selectinload(ArenaRun.results)))).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Arena run not found.")
    if not any(r.id == payload.winner_result_id for r in run.results):
        raise HTTPException(status_code=400, detail="Winner result ID not part of this arena run.")
    run.winner_result_id = payload.winner_result_id
    await db.commit()
    return _serialize(run)


@router.post("/{run_id}/judge")
async def invoke_arena_judge(run_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    run = (await db.execute(select(ArenaRun).where(ArenaRun.id == run_id, ArenaRun.user_id == user.id).options(selectinload(ArenaRun.results)))).scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Arena run not found.")
    try:
        updated = await judge_arena_run(db, run, user.id)
        updated = (await db.execute(select(ArenaRun).where(ArenaRun.id == updated.id).options(selectinload(ArenaRun.results)))).scalar_one()
        return _serialize(updated)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
