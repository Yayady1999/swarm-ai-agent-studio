from __future__ import annotations

import asyncio
from typing import Dict, List, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_factory
from app.models.provider import UsageRecord
from app.models.task import ArenaResult, ArenaRun
from app.providers.base import CompletionRequest
from app.providers.registry import get_available_providers, route_model
from app.orchestration.critic import extract_json_object


async def run_arena_comparison(
    run_id: str,
    user_id: str,
    targets: List[Tuple[str, str]],  # [(provider_id, model_id), ...]
) -> None:
    """Execute the identical prompt concurrently across multiple models and persist metrics."""
    session_factory = get_session_factory()
    async with session_factory() as db:
        run = (await db.execute(select(ArenaRun).where(ArenaRun.id == run_id, ArenaRun.user_id == user_id))).scalar_one_or_none()
        if not run:
            return
        available = {p.provider_id: p for p in await get_available_providers(db, user_id)}
        prompt = run.prompt
        system_prompt = run.system_prompt
        project_id = run.project_id

    async def _run_one(pid: str, mid: str) -> None:
        async with session_factory() as wdb:
            provider = available.get(pid)
            res = ArenaResult(run_id=run_id, provider_id=pid, model=mid, status="running")
            wdb.add(res)
            await wdb.commit()
            if not provider:
                res.status = "error"
                res.error_message = f"Provider '{pid}' is not configured or enabled."
                await wdb.commit()
                return
            try:
                comp = await provider.adapter.complete(
                    CompletionRequest(
                        model=mid,
                        system_prompt=system_prompt or "Provide a thorough, clear, well-structured answer.",
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0.4,
                        max_tokens=1600,
                        timeout_seconds=90,
                    ),
                    provider.api_key,
                    provider.base_url,
                )
                res.output = comp.content
                res.status = "completed"
                res.prompt_tokens = comp.prompt_tokens
                res.completion_tokens = comp.completion_tokens
                res.estimated_cost_usd = comp.estimated_cost_usd
                res.latency_ms = comp.latency_ms
                wdb.add(
                    UsageRecord(
                        user_id=user_id,
                        project_id=project_id,
                        agent_name="Model Arena",
                        provider_id=comp.provider_id,
                        model=comp.model,
                        prompt_tokens=comp.prompt_tokens,
                        completion_tokens=comp.completion_tokens,
                        total_tokens=comp.total_tokens,
                        estimated_cost_usd=comp.estimated_cost_usd,
                        latency_ms=comp.latency_ms,
                        success=True,
                    )
                )
            except Exception as exc:
                res.status = "error"
                res.error_message = str(exc)
            await wdb.commit()

    await asyncio.gather(*[_run_one(pid, mid) for pid, mid in targets])

    async with session_factory() as db:
        run = (await db.execute(select(ArenaRun).where(ArenaRun.id == run_id))).scalar_one_or_none()
        if run:
            run.status = "completed"
            await db.commit()


async def judge_arena_run(db: AsyncSession, run: ArenaRun, user_id: str) -> ArenaRun:
    results = list((await db.execute(select(ArenaResult).where(ArenaResult.run_id == run.id, ArenaResult.status == "completed"))).scalars().all())
    if len(results) < 2:
        raise ValueError("Need at least two completed model responses to invoke the judge.")
    judge = await route_model(db, user_id, run.prompt, role="judge", model_preference="quality")
    if not judge:
        raise ValueError("No AI provider configured to run the judge agent.")

    entries = []
    for idx, r in enumerate(results):
        entries.append(f"### Candidate {idx + 1} (id={r.id} | {r.provider_id}:{r.model} | latency={r.latency_ms}ms | cost=${r.estimated_cost_usd:.5f})\n{r.output[:3500]}")

    prompt = (
        "Evaluate these responses to the prompt below on quality, factual accuracy, usefulness, speed, and cost efficiency.\n"
        "Respond ONLY with JSON:\n"
        '{"winner_id": "...", "summary": "...", "scores": [{"id": "...", "overall": 0-10, "accuracy": 0-10, "usefulness": 0-10}]}\n\n'
        f"## Prompt\n{run.prompt}\n\n" + "\n\n".join(entries)
    )
    comp = await judge.adapter.complete(
        CompletionRequest(
            model=judge.model,
            system_prompt="You are an impartial Model Arena Judge. Return strict JSON.",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            max_tokens=1000,
            output_format="json",
            timeout_seconds=60,
        ),
        judge.api_key,
        judge.base_url,
    )
    parsed = extract_json_object(comp.content)
    scores_map: Dict[str, Dict] = {str(s.get("id")): s for s in parsed.get("scores", []) if isinstance(s, dict)}
    for r in results:
        if r.id in scores_map:
            s = scores_map[r.id]
            r.score_overall = float(s.get("overall", 0))
            r.score_accuracy = float(s.get("accuracy", 0))
            r.score_usefulness = float(s.get("usefulness", 0))
    winner_id = parsed.get("winner_id")
    if winner_id and any(r.id == winner_id for r in results):
        run.winner_result_id = winner_id
    run.judge_summary = parsed.get("summary") or comp.content[:1500]
    run.judge_provider_model = f"{comp.provider_id}:{comp.model}"
    await db.commit()
    await db.refresh(run)
    return run
