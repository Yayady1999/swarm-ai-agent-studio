from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, log_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decrypt_secret, encrypt_secret
from app.models.plugin import ApprovalRequest, PluginConnection
from app.models.user import User
from app.plugins.catalog import PLUGIN_CATALOG, PLUGIN_MAP
from app.plugins.executors import execute_plugin_tool
from app.plugins.mcp_client import MCPClient
from app.plugins.sandbox import is_consequential_tool, validate_safe_public_url

router = APIRouter(prefix="/api/plugins", tags=["plugins"])


class PluginConfigRequest(BaseModel):
    is_enabled: Optional[bool] = None
    config: Optional[Dict[str, str]] = None
    mcp_endpoint: Optional[str] = None
    require_approval_for_writes: Optional[bool] = None


class CustomMCPRequest(BaseModel):
    plugin_id: str = Field(min_length=2, max_length=60, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(min_length=2, max_length=120)
    category: str = "Development"
    description: str = ""
    mcp_endpoint: str = Field(min_length=8, max_length=500)
    bearer_token: str = ""


class ToolExecuteRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


@router.get("")
async def list_plugins(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = {
        r.plugin_id: r
        for r in (await db.execute(select(PluginConnection).where(PluginConnection.user_id == user.id))).scalars().all()
    }
    items = []
    for spec in PLUGIN_CATALOG:
        row = rows.get(spec.plugin_id)
        items.append(
            {
                "plugin_id": spec.plugin_id,
                "name": spec.name,
                "category": spec.category,
                "description": spec.description,
                "implementation_status": spec.implementation_status,
                "auth_type": spec.auth_type,
                "required_config_fields": spec.required_config_fields,
                "permissions": spec.permissions,
                "docs_note": spec.docs_note,
                "is_custom_mcp": False,
                "tools": [
                    {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                        "is_write_action": t.is_write_action,
                    }
                    for t in spec.tools
                ],
                "is_enabled": row.is_enabled if row else False,
                "status": row.status if row else (
                    "builtin_ready" if spec.implementation_status == "builtin_ready" and spec.auth_type == "none" else "not_configured"
                ),
                "mcp_endpoint": row.mcp_endpoint if row else "",
                "config_keys_set": row.config_keys_set if row else [],
                "require_approval_for_writes": row.require_approval_for_writes if row else True,
                "last_error": row.last_error if row else "",
            }
        )

    # Append user's custom MCP servers
    for pid, row in rows.items():
        if row.is_custom_mcp:
            items.append(
                {
                    "plugin_id": row.plugin_id,
                    "name": row.name,
                    "category": row.category,
                    "description": row.description,
                    "implementation_status": "custom_mcp",
                    "auth_type": "mcp_url",
                    "required_config_fields": [],
                    "permissions": row.permissions or ["mcp:external_tools"],
                    "docs_note": f"Custom MCP Server ({row.mcp_endpoint})",
                    "is_custom_mcp": True,
                    "tools": row.custom_tools or [],
                    "is_enabled": row.is_enabled,
                    "status": row.status,
                    "mcp_endpoint": row.mcp_endpoint,
                    "config_keys_set": row.config_keys_set,
                    "require_approval_for_writes": row.require_approval_for_writes,
                    "last_error": row.last_error,
                }
            )
    return {"plugins": items}


@router.put("/{plugin_id}")
async def configure_plugin(
    plugin_id: str,
    payload: PluginConfigRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    spec = PLUGIN_MAP.get(plugin_id)
    row = (
        await db.execute(
            select(PluginConnection).where(PluginConnection.user_id == user.id, PluginConnection.plugin_id == plugin_id)
        )
    ).scalar_one_or_none()
    if not row and not spec:
        raise HTTPException(status_code=404, detail=f"Plugin '{plugin_id}' not found.")
    if not row and spec:
        row = PluginConnection(
            user_id=user.id,
            plugin_id=spec.plugin_id,
            name=spec.name,
            category=spec.category,
            description=spec.description,
            permissions=spec.permissions,
        )
        db.add(row)

    existing_cfg: Dict[str, str] = {}
    if row.encrypted_config:
        try:
            existing_cfg = json.loads(decrypt_secret(row.encrypted_config))
        except Exception:
            existing_cfg = {}

    if payload.config is not None:
        for k, v in payload.config.items():
            if v.strip():
                existing_cfg[k] = v.strip()
            else:
                existing_cfg.pop(k, None)
        row.encrypted_config = encrypt_secret(json.dumps(existing_cfg))
        row.config_keys_set = list(existing_cfg.keys())

    if payload.mcp_endpoint is not None:
        ep = payload.mcp_endpoint.strip()
        if ep:
            validate_safe_public_url(ep)
        row.mcp_endpoint = ep

    if payload.is_enabled is not None:
        row.is_enabled = payload.is_enabled
    if payload.require_approval_for_writes is not None:
        row.require_approval_for_writes = payload.require_approval_for_writes

    # Compute honest status
    if spec and spec.implementation_status == "builtin_ready" and spec.auth_type == "none":
        row.status = "builtin_ready"
    elif existing_cfg or row.mcp_endpoint:
        row.status = "configured"
    else:
        row.status = "external_auth_required" if (spec and spec.implementation_status == "mcp_external_auth") else "not_configured"

    await db.commit()
    await log_audit(db, user.id, "plugin.configured", "plugin", plugin_id, details={"is_enabled": row.is_enabled, "status": row.status})
    return {"plugin_id": plugin_id, "is_enabled": row.is_enabled, "status": row.status, "config_keys_set": row.config_keys_set}


@router.post("/custom-mcp", status_code=201)
async def register_custom_mcp(
    payload: CustomMCPRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    validate_safe_public_url(payload.mcp_endpoint)
    tools: List[Dict[str, Any]] = []
    status = "configured"
    last_error = ""
    try:
        client = MCPClient(payload.mcp_endpoint, bearer_token=payload.bearer_token)
        await client.initialize()
        tools = await client.list_tools()
        status = "connected"
    except Exception as exc:
        last_error = str(exc)
        status = "error"

    cfg = {"access_token": payload.bearer_token} if payload.bearer_token else {}
    row = PluginConnection(
        user_id=user.id,
        plugin_id=payload.plugin_id,
        name=payload.name,
        category=payload.category,
        description=payload.description or f"Custom MCP plugin server at {payload.mcp_endpoint}",
        is_custom_mcp=True,
        mcp_endpoint=payload.mcp_endpoint,
        is_enabled=(status == "connected"),
        status=status,
        encrypted_config=encrypt_secret(json.dumps(cfg)) if cfg else "",
        config_keys_set=list(cfg.keys()),
        custom_tools=tools,
        last_error=last_error,
        last_tested_at=datetime.now(timezone.utc),
    )
    db.add(row)
    await db.commit()
    await log_audit(db, user.id, "plugin.mcp_registered", "plugin", payload.plugin_id, details={"endpoint": payload.mcp_endpoint, "tools": len(tools), "status": status})
    return {"plugin_id": row.plugin_id, "status": status, "tools_discovered": len(tools), "tools": tools, "error": last_error}


@router.post("/{plugin_id}/execute")
async def run_plugin_tool(
    plugin_id: str,
    payload: ToolExecuteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (
        await db.execute(
            select(PluginConnection).where(PluginConnection.user_id == user.id, PluginConnection.plugin_id == plugin_id)
        )
    ).scalar_one_or_none()
    spec = PLUGIN_MAP.get(plugin_id)
    if not spec and not row:
        raise HTTPException(status_code=404, detail=f"Plugin '{plugin_id}' not found.")

    if row and not row.is_enabled:
        raise HTTPException(status_code=400, detail=f"Plugin '{plugin_id}' is disabled. Enable it before executing tools.")

    is_write = False
    if spec:
        tool_def = next((t for t in spec.tools if t.name == payload.tool_name), None)
        is_write = tool_def.is_write_action if tool_def else False
    require_approval = row.require_approval_for_writes if row else True

    if require_approval and is_consequential_tool(payload.tool_name, is_write):
        appr = ApprovalRequest(
            user_id=user.id,
            agent_name="Direct Tool Execution",
            plugin_id=plugin_id,
            tool_name=payload.tool_name,
            action_summary=f"Execute consequential tool '{payload.tool_name}' on plugin '{plugin_id}'.",
            arguments=payload.arguments,
            risk_level="high",
            status="pending",
        )
        db.add(appr)
        await db.commit()
        await db.refresh(appr)
        return {
            "status": "awaiting_approval",
            "approval_id": appr.id,
            "message": f"Action '{payload.tool_name}' paused for human-in-the-loop approval.",
        }

    cfg: Dict[str, str] = {}
    if row and row.encrypted_config:
        cfg = json.loads(decrypt_secret(row.encrypted_config))

    user_dir = str(Path(get_settings().upload_dir) / user.id)
    try:
        res = await execute_plugin_tool(
            plugin_id=plugin_id,
            tool_name=payload.tool_name,
            arguments=payload.arguments,
            config=cfg,
            mcp_endpoint=row.mcp_endpoint if row else "",
            attachment_scope_dir=user_dir,
        )
        await log_audit(db, user.id, "plugin.tool_executed", "plugin", plugin_id, details={"tool": payload.tool_name})
        return {"status": "completed", "result": res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
