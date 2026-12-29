from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import Agent
from app.models.plugin import ApprovalRequest
from app.models.provider import UsageRecord
from app.models.workflow import Workflow, WorkflowRun
from app.providers.base import CompletionRequest
from app.providers.registry import invoke_with_fallback, route_model


def topological_order(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_id = {n["id"]: n for n in nodes}
    indegree: Dict[str, int] = {n["id"]: 0 for n in nodes}
    adj: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        src, dst = e.get("source"), e.get("target")
        if src in by_id and dst in by_id:
            adj[src].append(dst)
            indegree[dst] += 1
    q = deque(nid for nid, deg in indegree.items() if deg == 0)
    ordered = []
    while q:
        nid = q.popleft()
        ordered.append(by_id[nid])
        for nxt in adj[nid]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)
    # Fallback append for any nodes in cycles
    seen = {n["id"] for n in ordered}
    for n in nodes:
        if n["id"] not in seen:
            ordered.append(n)
    return ordered


async def execute_workflow(db: AsyncSession, wf: Workflow, run: WorkflowRun, user_id: str) -> WorkflowRun:
    """Execute a React Flow DAG workflow step-by-step with real agents, conditions, and approval pauses."""
    nodes = wf.nodes or []
    edges = wf.edges or []
    if not nodes:
        run.status = "failed"
        run.error_message = "Workflow has no nodes to execute."
        run.completed_at = datetime.now(timezone.utc)
        await db.commit()
        return run

    ordered = topological_order(nodes, edges)
    incoming: Dict[str, List[str]] = defaultdict(list)
    for e in edges:
        incoming[e.get("target", "")].append(e.get("source", ""))

    run.status = "running"
    node_results: Dict[str, Any] = dict(run.node_results or {})
    total_tokens = run.total_tokens
    total_cost = run.estimated_cost_usd
    last_output = run.input_prompt

    for node in ordered:
        nid = node["id"]
        if node_results.get(nid, {}).get("status") == "completed":
            last_output = node_results[nid].get("output", last_output)
            continue

        data = node.get("data") or {}
        ntype = data.get("nodeType") or node.get("type") or "agent"
        label = data.get("label") or nid

        if ntype == "input":
            node_results[nid] = {"label": label, "type": "input", "status": "completed", "output": run.input_prompt}
            last_output = run.input_prompt
            continue

        upstream = "\n\n".join(
            f"### Upstream ({node_results[src].get('label', src)})\n{node_results[src].get('output', '')[:3000]}"
            for src in incoming.get(nid, [])
            if src in node_results and node_results[src].get("output")
        ) or run.input_prompt

        if ntype == "approval":
            existing_appr = (
                await db.execute(
                    select(ApprovalRequest).where(
                        ApprovalRequest.workflow_run_id == run.id,
                        ApprovalRequest.tool_name == f"workflow_gate:{nid}",
                    )
                )
            ).scalar_one_or_none()
            if existing_appr and existing_appr.status == "approved":
                node_results[nid] = {"label": label, "type": "approval", "status": "completed", "output": upstream}
                continue
            if existing_appr and existing_appr.status == "rejected":
                node_results[nid] = {"label": label, "type": "approval", "status": "rejected", "output": ""}
                run.status = "cancelled"
                run.error_message = f"Rejected at approval gate '{label}'."
                run.node_results = node_results
                run.completed_at = datetime.now(timezone.utc)
                await db.commit()
                return run
            appr = ApprovalRequest(
                user_id=user_id,
                project_id=wf.project_id,
                workflow_run_id=run.id,
                agent_name="Workflow Approval Gate",
                plugin_id="workflow",
                tool_name=f"workflow_gate:{nid}",
                action_summary=f"Approve continuation past '{label}' in workflow '{wf.name}'.",
                arguments={"node_id": nid, "preview": upstream[:600]},
                risk_level="medium",
                status="pending",
            )
            db.add(appr)
            node_results[nid] = {"label": label, "type": "approval", "status": "awaiting_approval", "output": upstream[:600]}
            run.status = "awaiting_approval"
            run.node_results = node_results
            await db.commit()
            return run

        if ntype == "condition":
            expr = str(data.get("condition", "")).strip().lower()
            passed = True if not expr else (expr in upstream.lower())
            node_results[nid] = {
                "label": label,
                "type": "condition",
                "status": "completed",
                "passed": passed,
                "output": f"Condition '{expr or 'always true'}' evaluated to **{passed}**.\n\n{upstream[:1500]}",
            }
            last_output = node_results[nid]["output"]
            continue

        if ntype == "output":
            node_results[nid] = {"label": label, "type": "output", "status": "completed", "output": upstream}
            last_output = upstream
            continue

        # Agent execution node
        agent = None
        if data.get("agentId"):
            agent = (await db.execute(select(Agent).where(Agent.id == data["agentId"], Agent.user_id == user_id))).scalar_one_or_none()
        resolved = await route_model(
            db,
            user_id,
            f"{label} {data.get('instructions', '')} {upstream[:300]}",
            role=agent.role if agent else "Specialist",
            preferred_provider=agent.provider_id if agent else "auto",
            preferred_model=agent.model if agent else "auto",
        )
        if not resolved:
            run.status = "failed"
            run.error_message = "No AI provider connected. Add a key in Settings to execute workflows."
            run.node_results = node_results
            run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            return run

        instructions = data.get("instructions") or f"Process the upstream input and complete the '{label}' step."
        try:
            comp, _, _ = await invoke_with_fallback(
                db,
                user_id,
                resolved,
                CompletionRequest(
                    model=resolved.model,
                    system_prompt=agent.system_prompt if agent else f"You are executing the '{label}' node of an automated AI workflow.",
                    messages=[{"role": "user", "content": f"## Instructions\n{instructions}\n\n## Input\n{upstream}"}],
                    temperature=agent.temperature if agent else 0.4,
                    max_tokens=agent.max_tokens if agent else 1500,
                    timeout_seconds=90,
                ),
            )
            total_tokens += comp.total_tokens
            total_cost += comp.estimated_cost_usd
            last_output = comp.content
            node_results[nid] = {
                "label": label,
                "type": "agent",
                "status": "completed",
                "agent": agent.name if agent else label,
                "provider": comp.provider_id,
                "model": comp.model,
                "tokens": comp.total_tokens,
                "cost": comp.estimated_cost_usd,
                "latency_ms": comp.latency_ms,
                "output": comp.content,
            }
            db.add(
                UsageRecord(
                    user_id=user_id,
                    project_id=wf.project_id,
                    agent_id=agent.id if agent else None,
                    agent_name=agent.name if agent else label,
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
            node_results[nid] = {"label": label, "type": "agent", "status": "failed", "error": str(exc)}
            run.status = "failed"
            run.error_message = f"Node '{label}' failed: {exc}"
            run.node_results = node_results
            run.completed_at = datetime.now(timezone.utc)
            await db.commit()
            return run

    run.node_results = node_results
    run.final_output = last_output
    run.total_tokens = total_tokens
    run.estimated_cost_usd = round(total_cost, 6)
    run.status = "completed"
    run.completed_at = datetime.now(timezone.utc)
    wf.last_run_at = datetime.now(timezone.utc)
    await db.commit()
    return run
