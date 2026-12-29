from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.security import decrypt_secret
from app.models.agent import Agent
from app.models.memory import MemoryEntry
from app.models.plugin import PluginConnection
from app.models.provider import UsageRecord
from app.models.task import ExecutionEvent, Subtask, Task, TaskMessage
from app.orchestration.critic import build_critic_prompt, extract_json_object, normalize_confidence_map
from app.orchestration.event_bus import event_bus
from app.orchestration.memory_service import format_memories_for_prompt, retrieve_relevant_memories
from app.plugins.executors import execute_plugin_tool
from app.providers.base import CompletionRequest, ProviderError
from app.providers.registry import get_available_providers, invoke_with_fallback, route_model

# Track active asyncio background tasks for cancellation
_ACTIVE_TASK_HANDLES: Dict[str, asyncio.Task[Any]] = {}
_CANCEL_FLAGS: set[str] = set()


def request_cancel(task_id: str) -> None:
    _CANCEL_FLAGS.add(task_id)
    handle = _ACTIVE_TASK_HANDLES.get(task_id)
    if handle and not handle.done():
        handle.cancel()


def _is_cancelled(task_id: str) -> bool:
    return task_id in _CANCEL_FLAGS


def choose_auto_mode(prompt: str, agent_count: int) -> str:
    lower = prompt.lower()
    if any(k in lower for k in ("debate", "pros and cons", "argue", "vs ", "versus", "which approach")):
        return "debate"
    if any(k in lower for k in ("manage", "roadmap", "end-to-end", "launch plan", "coordinate", "delegate")):
        return "hierarchical"
    if any(k in lower for k in ("research", "compare", "evaluate", "report", "analyze", "audit", "strategy")) or agent_count >= 2:
        return "collaborative" if any(k in lower for k in ("review", "refine", "critique", "report", "recommend")) else "parallel"
    if len(prompt) < 120 and agent_count <= 1:
        return "solo"
    return "parallel"


async def _emit(
    db: AsyncSession,
    task_id: str,
    user_id: str,
    event_type: str,
    message: str,
    level: str = "info",
    subtask_id: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    ev = ExecutionEvent(
        task_id=task_id,
        subtask_id=subtask_id,
        event_type=event_type,
        level=level,
        message=message,
        payload=payload or {},
    )
    db.add(ev)
    await db.commit()
    await event_bus.publish(
        task_id,
        user_id,
        {
            "event_type": event_type,
            "level": level,
            "message": message,
            "subtask_id": subtask_id,
            "payload": payload or {},
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


async def _add_message(
    db: AsyncSession,
    task_id: str,
    user_id: str,
    sender: str,
    recipient: str,
    message_type: str,
    content: str,
    subtask_id: Optional[str] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> None:
    msg = TaskMessage(
        task_id=task_id,
        subtask_id=subtask_id,
        sender=sender,
        recipient=recipient,
        message_type=message_type,
        content=content[:12000],
        meta=meta or {},
    )
    db.add(msg)
    await db.commit()
    await event_bus.publish(
        task_id,
        user_id,
        {
            "event_type": "agent_message",
            "level": "info",
            "message": f"{sender} → {recipient} ({message_type})",
            "subtask_id": subtask_id,
            "payload": {
                "sender": sender,
                "recipient": recipient,
                "message_type": message_type,
                "content": content[:2000],
            },
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


async def _load_attachment_context(attachments: List[Dict[str, Any]], user_id: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Read uploaded user attachments safely using built-in Document/PDF/CSV plugins."""
    if not attachments:
        return "", []
    settings = get_settings()
    user_dir = str(Path(settings.upload_dir) / user_id)
    sections: List[str] = []
    tool_logs: List[Dict[str, Any]] = []
    for att in attachments[:5]:
        fname = str(att.get("stored_name") or att.get("filename") or "")
        display = str(att.get("filename") or fname)
        if not fname:
            continue
        lower = fname.lower()
        try:
            if lower.endswith(".pdf"):
                res = await execute_plugin_tool("pdf_analysis", "analyze_pdf", {"filename": fname, "max_pages": 10}, {}, attachment_scope_dir=user_dir)
                tool_logs.append({"plugin": "pdf_analysis", "tool": "analyze_pdf", "filename": display, "ok": True})
                sections.append(f"### Attachment (PDF): {display}\n{res.get('content', '')[:5000]}")
            elif lower.endswith(".csv"):
                res = await execute_plugin_tool("csv_analyzer", "profile_csv", {"filename": fname}, {}, attachment_scope_dir=user_dir)
                tool_logs.append({"plugin": "csv_analyzer", "tool": "profile_csv", "filename": display, "ok": True})
                sections.append(f"### Attachment (CSV profile): {display}\nRows: {res.get('row_count')}\nColumns: {res.get('columns')}\nSample: {res.get('sample_rows')}")
            else:
                res = await execute_plugin_tool("document_reader", "read_document", {"filename": fname}, {}, attachment_scope_dir=user_dir)
                tool_logs.append({"plugin": "document_reader", "tool": "read_document", "filename": display, "ok": True})
                sections.append(f"### Attachment: {display}\n{res.get('content', '')[:5000]}")
        except Exception as exc:
            tool_logs.append({"plugin": "document_reader", "tool": "read_attachment", "filename": display, "ok": False, "error": str(exc)})
    return "\n\n".join(sections), tool_logs


async def _maybe_gather_web_context(db: AsyncSession, user_id: str, prompt: str, enabled_plugins: List[str]) -> Tuple[str, List[Dict[str, Any]]]:
    """If the user enabled web_search and task explicitly asks to research/compare online, execute real search."""
    if "web_search" not in enabled_plugins:
        return "", []
    lower = prompt.lower()
    if not any(k in lower for k in ("research", "latest", "current", "pricing", "compare", "news", "top five", "top 5")):
        return "", []
    row = (
        await db.execute(
            select(PluginConnection).where(PluginConnection.user_id == user_id, PluginConnection.plugin_id == "web_search")
        )
    ).scalar_one_or_none()
    if not row or not row.is_enabled:
        return "", []
    cfg: Dict[str, str] = {}
    if row.encrypted_config:
        try:
            import json
            cfg = json.loads(decrypt_secret(row.encrypted_config))
        except Exception:
            cfg = {}
    try:
        res = await execute_plugin_tool("web_search", "search_web", {"query": prompt[:140], "max_results": 4}, cfg)
        items = res.get("results", [])
        if not items:
            return "", [{"plugin": "web_search", "tool": "search_web", "ok": True, "count": 0, "engine": res.get("engine")}]
        lines = [f"- [{it.get('title')}]({it.get('url')}): {it.get('snippet', '')}" for it in items]
        return (
            f"### Live Web Search Context (engine: {res.get('engine')})\n" + "\n".join(lines),
            [{"plugin": "web_search", "tool": "search_web", "ok": True, "count": len(items), "engine": res.get("engine")}],
        )
    except Exception as exc:
        return "", [{"plugin": "web_search", "tool": "search_web", "ok": False, "error": str(exc)}]


async def _record_usage(
    db: AsyncSession,
    task: Task,
    subtask: Subtask,
    provider_id: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    cost: float,
    latency_ms: int,
    success: bool,
    error_message: str = "",
) -> None:
    db.add(
        UsageRecord(
            user_id=task.user_id,
            project_id=task.project_id,
            task_id=task.id,
            subtask_id=subtask.id,
            agent_id=subtask.agent_id,
            agent_name=subtask.agent_name,
            provider_id=provider_id,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=cost,
            latency_ms=latency_ms,
            success=success,
            error_message=error_message,
        )
    )
    await db.commit()


async def _run_single_subtask(
    db: AsyncSession,
    task: Task,
    subtask: Subtask,
    agent: Optional[Agent],
    context_text: str,
    budget_remaining: float,
    remaining_seconds: int,
) -> Tuple[str, int, float, int]:
    """Execute one subtask against a real AI provider with routing, retries, fallback, and telemetry."""
    if _is_cancelled(task.id):
        subtask.status = "cancelled"
        await db.commit()
        raise asyncio.CancelledError("Task cancelled by user")

    if budget_remaining <= 0.0:
        subtask.status = "failed"
        subtask.error_message = "Task budget limit reached before starting this subtask."
        await db.commit()
        await _emit(db, task.id, task.user_id, "budget_limit", subtask.error_message, level="warning", subtask_id=subtask.id)
        return "", 0, 0.0, 0

    pref_provider = task.override_provider_id or (agent.provider_id if agent else "auto")
    pref_model = task.override_model or (agent.model if agent else "auto")
    resolved = await route_model(
        db=db,
        user_id=task.user_id,
        prompt=f"{subtask.title}\n{subtask.instructions}",
        role=subtask.agent_role,
        preferred_provider=pref_provider,
        preferred_model=pref_model,
        model_preference=task.model_preference,
        budget_limit_usd=min(budget_remaining, agent.budget_limit_usd if agent else budget_remaining),
    )
    if not resolved:
        raise ProviderError("none", "No AI provider key is configured. Add a Gemini, OpenAI, Anthropic, OpenRouter, or Ollama connection in Settings.", retryable=False)

    subtask.status = "running"
    subtask.provider_id = resolved.provider_id
    subtask.model = resolved.model
    subtask.routing_reason = resolved.reason
    await db.commit()
    await _emit(
        db,
        task.id,
        task.user_id,
        "subtask_started",
        f"{subtask.agent_name} started '{subtask.title}' via {resolved.provider_id}:{resolved.model}",
        subtask_id=subtask.id,
        payload={"agent": subtask.agent_name, "provider": resolved.provider_id, "model": resolved.model, "reason": resolved.reason, "stage": subtask.stage},
    )

    # Scoped memory injection
    mem_context = ""
    if not agent or agent.memory_scope != "none":
        memories = await retrieve_relevant_memories(
            db,
            user_id=task.user_id,
            query=f"{task.prompt} {subtask.title}",
            project_id=task.project_id,
            agent_id=agent.id if agent else None,
            task_id=task.id,
            limit=4,
        )
        mem_context = format_memories_for_prompt(memories)

    # Optional live web search context for researchers/critics when enabled
    web_ctx, web_logs = await _maybe_gather_web_context(
        db, task.user_id, subtask.title + " " + task.prompt, agent.enabled_plugins if agent else []
    )
    if web_logs:
        subtask.tool_calls = [*(subtask.tool_calls or []), *web_logs]
        await db.commit()
        await _emit(
            db,
            task.id,
            task.user_id,
            "tool_call",
            f"{subtask.agent_name} invoked web_search ({web_logs[0].get('engine', 'search')})",
            subtask_id=subtask.id,
            payload=web_logs[0],
        )

    system_prompt = (
        agent.system_prompt
        if agent
        else f"You are {subtask.agent_name}, a specialized {subtask.agent_role} agent inside SWARM."
    )
    if agent and agent.output_format == "json":
        system_prompt += "\nRespond with valid JSON only."

    user_sections = [f"## Subtask: {subtask.title}\n{subtask.instructions}"]
    if context_text:
        user_sections.append(f"## Shared Swarm Context\n{context_text[:10000]}")
    if web_ctx:
        user_sections.append(web_ctx)
    if mem_context:
        user_sections.append(f"## Memory Bank\n{mem_context}")

    req_timeout = max(15, min(remaining_seconds, agent.max_execution_seconds if agent else 90))
    req = CompletionRequest(
        model=resolved.model,
        system_prompt=system_prompt,
        messages=[{"role": "user", "content": "\n\n".join(user_sections)}],
        temperature=agent.temperature if agent else 0.4,
        max_tokens=agent.max_tokens if agent else 1800,
        reasoning_level=agent.reasoning_level if agent else "medium",
        timeout_seconds=req_timeout,
        output_format="json" if (agent and agent.output_format == "json") else "markdown",
    )

    try:
        resp, retries, fallback_errors = await invoke_with_fallback(db, task.user_id, resolved, req, max_retries=2)
    except Exception as exc:
        subtask.status = "failed"
        subtask.error_message = str(exc)
        await db.commit()
        await _record_usage(db, task, subtask, resolved.provider_id, resolved.model, 0, 0, 0.0, 0, False, str(exc))
        await _emit(db, task.id, task.user_id, "subtask_failed", f"{subtask.agent_name} failed: {exc}", level="error", subtask_id=subtask.id)
        if agent:
            agent.total_runs += 1
            await db.commit()
        raise

    subtask.status = "completed"
    subtask.provider_id = resp.provider_id
    subtask.model = resp.model
    subtask.output = resp.content
    subtask.prompt_tokens = resp.prompt_tokens
    subtask.completion_tokens = resp.completion_tokens
    subtask.estimated_cost_usd = resp.estimated_cost_usd
    subtask.latency_ms = resp.latency_ms
    subtask.retries = retries
    subtask.completed_at = datetime.now(timezone.utc)
    if fallback_errors:
        subtask.routing_reason += f" | Fallback occurred after: {'; '.join(fallback_errors[:2])}"
    await db.commit()

    if agent:
        agent.total_runs += 1
        agent.successful_runs += 1
        await db.commit()

    await _record_usage(db, task, subtask, resp.provider_id, resp.model, resp.prompt_tokens, resp.completion_tokens, resp.estimated_cost_usd, resp.latency_ms, True)
    await _emit(
        db,
        task.id,
        task.user_id,
        "subtask_completed",
        f"{subtask.agent_name} completed '{subtask.title}' ({resp.total_tokens} tokens, ${resp.estimated_cost_usd:.4f}, {resp.latency_ms}ms)",
        subtask_id=subtask.id,
        payload={"agent": subtask.agent_name, "provider": resp.provider_id, "model": resp.model, "tokens": resp.total_tokens, "cost": resp.estimated_cost_usd, "latency_ms": resp.latency_ms, "stage": subtask.stage},
    )
    return resp.content, resp.total_tokens, resp.estimated_cost_usd, retries


async def _plan_subtasks_with_agents(
    db: AsyncSession,
    task: Task,
    agents: List[Agent],
    mode: str,
) -> List[Dict[str, Any]]:
    """Build concrete subtasks assigned to user agents. Uses real LLM planner when mode != solo."""
    if mode == "solo" or len(agents) <= 1 and mode not in {"debate", "hierarchical"}:
        a = agents[0] if agents else None
        return [{
            "agent": a,
            "agent_name": a.name if a else "General Assistant",
            "agent_role": a.role if a else "Generalist",
            "title": task.title,
            "instructions": task.prompt,
            "stage": "execute",
        }]

    roster_lines = [f"- id={a.id} | name={a.name} | role={a.role} | capabilities={','.join(a.capabilities or [])}" for a in agents]
    if mode == "debate":
        chosen = agents[:3] if len(agents) >= 2 else [agents[0], agents[0]]
        if len(chosen) == 2 and chosen[0].id == chosen[1].id:
            return [
                {"agent": chosen[0], "agent_name": f"{chosen[0].name} (Advocate A)", "agent_role": "Advocate", "title": "Proposal A: Optimal Primary Approach", "instructions": f"Argue for the strongest primary approach to this task, highlighting evidence, benefits, and concrete execution steps.\n\nTask: {task.prompt}", "stage": "debate"},
                {"agent": chosen[0], "agent_name": f"{chosen[0].name} (Challenger B)", "agent_role": "Challenger", "title": "Proposal B: Contrarian Alternative", "instructions": f"Propose a meaningfully different alternative approach, challenge mainstream assumptions, and highlight risks.\n\nTask: {task.prompt}", "stage": "debate"},
            ]
        return [
            {
                "agent": a,
                "agent_name": a.name,
                "agent_role": a.role,
                "title": f"Debate Position {i + 1}: {a.name}",
                "instructions": f"Independently propose the strongest solution from your {a.role} perspective, stating trade-offs and risks.\n\nTask: {task.prompt}",
                "stage": "debate",
            }
            for i, a in enumerate(chosen)
        ]

    # Try real LLM task decomposition
    planner_provider = await route_model(
        db, task.user_id, task.prompt, role="planner", model_preference="fast", budget_limit_usd=task.budget_limit_usd
    )
    if planner_provider:
        plan_prompt = (
            "Decompose the user's task into 2 to 4 concrete, complementary subtasks assigned to the available agents.\n"
            "Return ONLY a JSON object with this exact shape:\n"
            '{"rationale": "...", "subtasks": [{"agent_id": "...", "title": "...", "instructions": "..."}]}\n\n'
            f"Orchestration mode: {mode}\n"
            f"Task: {task.prompt}\n\n"
            "Available agents:\n" + "\n".join(roster_lines)
        )
        try:
            resp, _, _ = await invoke_with_fallback(
                db,
                task.user_id,
                planner_provider,
                CompletionRequest(
                    model=planner_provider.model,
                    system_prompt="You are SWARM's Orchestration Planner. Produce concise, non-overlapping subtask assignments as valid JSON.",
                    messages=[{"role": "user", "content": plan_prompt}],
                    temperature=0.2,
                    max_tokens=900,
                    output_format="json",
                    timeout_seconds=45,
                ),
                max_retries=1,
            )
            parsed = extract_json_object(resp.content)
            raw_subs = parsed.get("subtasks")
            if isinstance(raw_subs, list) and len(raw_subs) >= 2:
                by_id = {a.id: a for a in agents}
                planned = []
                for idx, item in enumerate(raw_subs[:4]):
                    chosen = by_id.get(str(item.get("agent_id", ""))) or agents[idx % len(agents)]
                    planned.append({
                        "agent": chosen,
                        "agent_name": chosen.name,
                        "agent_role": chosen.role,
                        "title": str(item.get("title", f"Subtask {idx + 1}"))[:180],
                        "instructions": str(item.get("instructions", task.prompt)),
                        "stage": "execute",
                    })
                task.execution_plan = {
                    "mode": mode,
                    "planner": f"{resp.provider_id}:{resp.model}",
                    "rationale": parsed.get("rationale", "LLM-decomposed plan"),
                    "subtask_count": len(planned),
                }
                await db.commit()
                return planned
        except Exception:
            pass

    # Deterministic fallback plan (uses actual agents for execution)
    chosen = agents[:4]
    return [
        {
            "agent": a,
            "agent_name": a.name,
            "agent_role": a.role,
            "title": f"{a.role} Analysis: {task.title[:80]}",
            "instructions": f"Contribute your specialized {a.role} analysis toward the following task:\n\n{task.prompt}",
            "stage": "execute",
        }
        for a in chosen
    ]


async def execute_swarm_task(task_id: str) -> None:
    """Async background worker orchestrating a full SWARM task lifecycle."""
    session_factory = get_session_factory()
    t0 = time.perf_counter()
    try:
        async with session_factory() as db:
            task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if not task:
                return

            task.status = "analyzing"
            task.started_at = datetime.now(timezone.utc)
            await db.commit()
            await _emit(db, task.id, task.user_id, "task_started", f"Analyzing task: {task.title}")

            # Verify at least one real AI provider is available
            available = await get_available_providers(db, task.user_id)
            if not available:
                task.status = "failed"
                task.error_message = (
                    "No AI provider is configured yet. Open Settings → AI Provider Vault, connect your "
                    "Google Gemini (or OpenAI / Anthropic / OpenRouter / Ollama) key, and retry this task."
                )
                task.completed_at = datetime.now(timezone.utc)
                await db.commit()
                await _emit(db, task.id, task.user_id, "task_failed", task.error_message, level="error")
                return

            # Load assigned agents or select from user's active roster
            if task.assigned_agent_ids:
                agents = list(
                    (await db.execute(select(Agent).where(Agent.user_id == task.user_id, Agent.id.in_(task.assigned_agent_ids)))).scalars().all()
                )
            else:
                agents = list(
                    (await db.execute(select(Agent).where(Agent.user_id == task.user_id, Agent.is_active.is_(True)).order_by(Agent.created_at.asc()).limit(6))).scalars().all()
                )
            if not agents:
                task.status = "failed"
                task.error_message = "No active agents found. Create or deploy agents from Agent Studio or Agent Marketplace."
                task.completed_at = datetime.now(timezone.utc)
                await db.commit()
                await _emit(db, task.id, task.user_id, "task_failed", task.error_message, level="error")
                return

            mode = choose_auto_mode(task.prompt, len(agents)) if task.mode == "auto" else task.mode
            task.resolved_mode = mode
            task.status = "planning"
            await db.commit()
            await _emit(db, task.id, task.user_id, "mode_selected", f"Orchestration mode resolved to **{mode.upper()}** across {len(agents)} agent(s).", payload={"mode": mode, "agent_count": len(agents)})

            # Load attachments context
            att_context, att_logs = await _load_attachment_context(task.attachments or [], task.user_id)
            if att_logs:
                await _emit(db, task.id, task.user_id, "attachments_loaded", f"Loaded {len(att_logs)} attachment(s) into scoped context.", payload={"attachments": att_logs})

            # Build plan
            planned_defs = await _plan_subtasks_with_agents(db, task, agents, mode)
            subtasks: List[Tuple[Subtask, Optional[Agent]]] = []
            for idx, p in enumerate(planned_defs):
                st = Subtask(
                    task_id=task.id,
                    agent_id=p["agent"].id if p["agent"] else None,
                    agent_name=p["agent_name"],
                    agent_role=p["agent_role"],
                    title=p["title"],
                    instructions=p["instructions"],
                    stage=p["stage"],
                    order_index=idx,
                    status="pending",
                )
                db.add(st)
                subtasks.append((st, p["agent"]))
            await db.commit()
            if not task.execution_plan:
                task.execution_plan = {"mode": mode, "subtask_count": len(subtasks), "planner": "structured_assignment"}
                await db.commit()

            await _emit(
                db, task.id, task.user_id, "plan_ready",
                f"Execution plan created with {len(subtasks)} subtask(s).",
                payload={"subtasks": [{"id": st.id, "agent": st.agent_name, "title": st.title, "stage": st.stage} for st, _ in subtasks]},
            )

            task.status = "running"
            await db.commit()

            total_tokens = 0
            total_cost = 0.0
            total_retries = 0
            outputs: List[Dict[str, str]] = []

            def remaining_time() -> int:
                return max(10, task.deadline_seconds - int(time.perf_counter() - t0))

            # ── Mode Execution ───────────────────────────────────────────────
            if mode == "solo":
                st, ag = subtasks[0]
                text, toks, cost, rets = await _run_single_subtask(db, task, st, ag, att_context, task.budget_limit_usd, remaining_time())
                total_tokens += toks; total_cost += cost; total_retries += rets
                outputs.append({"agent_name": st.agent_name, "role": st.agent_role, "title": st.title, "output": text})
                await _add_message(db, task.id, task.user_id, st.agent_name, "user", "finding", text, subtask_id=st.id)

            elif mode == "parallel":
                # Execute independent subtasks concurrently in isolated sessions so SQLite async stays safe
                async def _exec_worker(st_id: str, ag_id: Optional[str]) -> Tuple[str, str, str, str, int, float, int]:
                    async with session_factory() as wdb:
                        wt = (await wdb.execute(select(Task).where(Task.id == task_id))).scalar_one()
                        wst = (await wdb.execute(select(Subtask).where(Subtask.id == st_id))).scalar_one()
                        wag = (await wdb.execute(select(Agent).where(Agent.id == ag_id))).scalar_one_or_none() if ag_id else None
                        txt, tk, cs, rt = await _run_single_subtask(wdb, wt, wst, wag, att_context, max(0.05, task.budget_limit_usd / max(1, len(subtasks))), remaining_time())
                        await _add_message(wdb, wt.id, wt.user_id, wst.agent_name, "swarm", "finding", txt, subtask_id=wst.id)
                        return wst.agent_name, wst.agent_role, wst.title, txt, tk, cs, rt

                results = await asyncio.gather(*[_exec_worker(st.id, ag.id if ag else None) for st, ag in subtasks], return_exceptions=True)
                for res in results:
                    if isinstance(res, Exception):
                        continue
                    aname, arole, stitle, txt, tk, cs, rt = res
                    total_tokens += tk; total_cost += cs; total_retries += rt
                    outputs.append({"agent_name": aname, "role": arole, "title": stitle, "output": txt})

            elif mode == "collaborative":
                shared = att_context
                for st, ag in subtasks:
                    text, toks, cost, rets = await _run_single_subtask(
                        db, task, st, ag, shared, max(0.01, task.budget_limit_usd - total_cost), remaining_time()
                    )
                    total_tokens += toks; total_cost += cost; total_retries += rets
                    outputs.append({"agent_name": st.agent_name, "role": st.agent_role, "title": st.title, "output": text})
                    await _add_message(db, task.id, task.user_id, st.agent_name, "swarm", "finding", text, subtask_id=st.id)
                    shared += f"\n\n### Prior finding from {st.agent_name} ({st.title})\n{text[:3000]}"

            elif mode == "debate":
                # Round 1: Independent proposals in parallel
                async def _debate_worker(st_id: str, ag_id: Optional[str]) -> Tuple[str, str, str, str, int, float, int]:
                    async with session_factory() as wdb:
                        wt = (await wdb.execute(select(Task).where(Task.id == task_id))).scalar_one()
                        wst = (await wdb.execute(select(Subtask).where(Subtask.id == st_id))).scalar_one()
                        wag = (await wdb.execute(select(Agent).where(Agent.id == ag_id))).scalar_one_or_none() if ag_id else None
                        txt, tk, cs, rt = await _run_single_subtask(wdb, wt, wst, wag, att_context, max(0.05, task.budget_limit_usd * 0.6 / max(1, len(subtasks))), remaining_time())
                        await _add_message(wdb, wt.id, wt.user_id, wst.agent_name, "judge", "proposal", txt, subtask_id=wst.id)
                        return wst.agent_name, wst.agent_role, wst.title, txt, tk, cs, rt

                results = await asyncio.gather(*[_debate_worker(st.id, ag.id if ag else None) for st, ag in subtasks], return_exceptions=True)
                for res in results:
                    if isinstance(res, Exception):
                        continue
                    aname, arole, stitle, txt, tk, cs, rt = res
                    total_tokens += tk; total_cost += cs; total_retries += rt
                    outputs.append({"agent_name": aname, "role": arole, "title": stitle, "output": txt})

                # Judge subtask evaluates arguments and selects strongest solution
                if outputs and (task.budget_limit_usd - total_cost) > 0.01:
                    judge_st = Subtask(
                        task_id=task.id,
                        agent_name="Swarm Judge",
                        agent_role="Judge",
                        title="Evaluate Debate & Deliver Verdict",
                        instructions=(
                            "Compare every agent proposal rigorously. Score arguments on evidence, feasibility, risks, and completeness. "
                            "Declare the winning approach (or justified hybrid), note key disagreements, and produce the final answer."
                        ),
                        stage="judge",
                        order_index=len(subtasks),
                        status="pending",
                    )
                    db.add(judge_st)
                    await db.commit()
                    debate_blob = "\n\n".join(f"### {o['agent_name']} — {o['title']}\n{o['output'][:3500]}" for o in outputs)
                    jtxt, jtk, jcs, jrt = await _run_single_subtask(db, task, judge_st, None, debate_blob, task.budget_limit_usd - total_cost, remaining_time())
                    total_tokens += jtk; total_cost += jcs; total_retries += jrt
                    await _add_message(db, task.id, task.user_id, "Swarm Judge", "swarm", "verdict", jtxt, subtask_id=judge_st.id)
                    outputs.append({"agent_name": "Swarm Judge", "role": "Judge", "title": "Debate Verdict", "output": jtxt})

            else:  # hierarchical
                manager_agent = next((a for a in agents if a.role.lower() in {"manager", "planner", "strategist"}), agents[0])
                await _add_message(db, task.id, task.user_id, manager_agent.name, "specialists", "delegation", f"Delegating {len(subtasks)} specialist subtasks for '{task.title}'.")
                collected = att_context
                for st, ag in subtasks:
                    text, toks, cost, rets = await _run_single_subtask(db, task, st, ag, collected, max(0.01, task.budget_limit_usd - total_cost), remaining_time())
                    total_tokens += toks; total_cost += cost; total_retries += rets
                    outputs.append({"agent_name": st.agent_name, "role": st.agent_role, "title": st.title, "output": text})
                    await _add_message(db, task.id, task.user_id, st.agent_name, manager_agent.name, "finding", text, subtask_id=st.id)
                    collected += f"\n\n### Specialist Report: {st.agent_name} ({st.title})\n{text[:2800]}"

            if not outputs:
                raise RuntimeError("All subtasks failed to produce output. Check Execution Events for provider errors.")

            # ── Critic / Fact-Checker Stage (multi-agent runs) ───────────────
            confidence_map: Dict[str, Any] = {}
            if len(outputs) >= 2 and (task.budget_limit_usd - total_cost) > 0.01:
                task.status = "reviewing"
                await db.commit()
                critic_agent = next((a for a in agents if a.role.lower() in {"critic", "reviewer", "security"}), None)
                critic_st = Subtask(
                    task_id=task.id,
                    agent_id=critic_agent.id if critic_agent else None,
                    agent_name=critic_agent.name if critic_agent else "Fact Checker (Critic)",
                    agent_role="Critic",
                    title="Evidence Audit & Disagreement Check",
                    instructions=build_critic_prompt(task.prompt, outputs),
                    stage="critique",
                    order_index=90,
                    status="pending",
                )
                db.add(critic_st)
                await db.commit()
                try:
                    ctxt, ctk, ccs, crt = await _run_single_subtask(
                        db, task, critic_st, None, "", task.budget_limit_usd - total_cost, remaining_time()
                    )
                    total_tokens += ctk; total_cost += ccs; total_retries += crt
                    confidence_map = normalize_confidence_map(ctxt, [o["agent_name"] for o in outputs])
                    await _add_message(db, task.id, task.user_id, critic_st.agent_name, "swarm", "critique", ctxt, subtask_id=critic_st.id)
                except Exception:
                    confidence_map = normalize_confidence_map("", [o["agent_name"] for o in outputs])

            # ── Final Synthesis Stage ────────────────────────────────────────
            task.status = "synthesizing"
            await db.commit()
            if len(outputs) == 1:
                final_output = outputs[0]["output"]
            else:
                synth_st = Subtask(
                    task_id=task.id,
                    agent_name="Swarm Synthesizer",
                    agent_role="Synthesizer",
                    title="Final Consolidated Deliverable",
                    instructions=(
                        "Synthesize all verified agent findings (and critic notes if present) into a single, cohesive, "
                        "executive-ready deliverable answering the user's original task. Highlight agreements, resolved "
                        "disagreements, and explicit caveats where evidence is limited."
                    ),
                    stage="synthesize",
                    order_index=99,
                    status="pending",
                )
                db.add(synth_st)
                await db.commit()
                synth_ctx = f"## Original Task\n{task.prompt}\n\n" + "\n\n".join(
                    f"### {o['agent_name']} ({o['role']}) — {o['title']}\n{o['output'][:3500]}" for o in outputs
                )
                if confidence_map.get("disagreements") or confidence_map.get("unsupported_claims"):
                    synth_ctx += f"\n\n### Critic Disagreement & Evidence Notes\n{confidence_map}"
                final_output, stk, scs, srt = await _run_single_subtask(
                    db, task, synth_st, None, synth_ctx, max(0.05, task.budget_limit_usd - total_cost), remaining_time()
                )
                total_tokens += stk; total_cost += scs; total_retries += srt

            # Save concise summary to persistent Project Memory Bank
            db.add(
                MemoryEntry(
                    user_id=task.user_id,
                    project_id=task.project_id,
                    task_id=task.id,
                    scope="project",
                    title=f"Task Deliverable: {task.title[:140]}",
                    content=final_output[:2000],
                    tags=[mode, "deliverable"],
                    source="task_output",
                )
            )

            task.final_output = final_output
            task.confidence_map = confidence_map
            task.total_tokens = total_tokens
            task.estimated_cost_usd = round(total_cost, 6)
            task.retry_count = total_retries
            task.duration_ms = int((time.perf_counter() - t0) * 1000)
            task.status = "completed"
            task.completed_at = datetime.now(timezone.utc)
            await db.commit()

            await _emit(
                db, task.id, task.user_id, "task_completed",
                f"Swarm finished in {task.duration_ms / 1000:.1f}s ({total_tokens} tokens, ${total_cost:.4f}).",
                payload={"total_tokens": total_tokens, "estimated_cost_usd": round(total_cost, 6), "duration_ms": task.duration_ms, "mode": mode},
            )
    except asyncio.CancelledError:
        async with session_factory() as db:
            task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if task:
                task.status = "cancelled"
                task.completed_at = datetime.now(timezone.utc)
                task.duration_ms = int((time.perf_counter() - t0) * 1000)
                await db.commit()
                await _emit(db, task.id, task.user_id, "task_cancelled", "Execution was cancelled by user.", level="warning")
    except Exception as exc:
        async with session_factory() as db:
            task = (await db.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
            if task:
                task.status = "failed"
                task.error_message = str(exc)
                task.completed_at = datetime.now(timezone.utc)
                task.duration_ms = int((time.perf_counter() - t0) * 1000)
                await db.commit()
                await _emit(db, task.id, task.user_id, "task_failed", f"Execution failed: {exc}", level="error")
    finally:
        _ACTIVE_TASK_HANDLES.pop(task_id, None)
        _CANCEL_FLAGS.discard(task_id)


def schedule_task(task_id: str) -> None:
    handle = asyncio.create_task(execute_swarm_task(task_id))
    _ACTIVE_TASK_HANDLES[task_id] = handle
