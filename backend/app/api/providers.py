from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, log_audit
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decrypt_secret, encrypt_secret, mask_secret
from app.models.provider import ProviderConnection
from app.models.user import User
from app.providers.registry import provider_registry

router = APIRouter(prefix="/api/providers", tags=["providers"])


class ProviderUpsertRequest(BaseModel):
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    default_model: Optional[str] = None
    is_enabled: Optional[bool] = None
    priority: Optional[int] = Field(default=None, ge=1, le=100)


@router.get("")
async def list_providers(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    rows = {
        r.provider_id: r
        for r in (await db.execute(select(ProviderConnection).where(ProviderConnection.user_id == user.id))).scalars().all()
    }
    settings = get_settings()
    env_map = {
        "gemini": bool(settings.gemini_api_key),
        "openai": bool(settings.openai_api_key),
        "anthropic": bool(settings.anthropic_api_key),
        "openrouter": bool(settings.openrouter_api_key),
        "ollama": False,
    }
    items = []
    for adapter in provider_registry.list_adapters():
        row = rows.get(adapter.provider_id)
        catalog = [m.__dict__ for m in adapter.catalog_models()]
        env_present = env_map.get(adapter.provider_id, False)
        status = row.status if row else ("configured" if env_present else "unconfigured")
        items.append(
            {
                "provider_id": adapter.provider_id,
                "display_name": adapter.display_name,
                "description": adapter.description,
                "requires_api_key": adapter.requires_api_key,
                "docs_url": adapter.docs_url,
                "key_env_var": adapter.key_env_var,
                "default_base_url": adapter.default_base_url,
                "base_url": (row.base_url if row and row.base_url else adapter.default_base_url),
                "default_model": (row.default_model if row and row.default_model else adapter.default_model),
                "has_key": bool((row and row.encrypted_api_key) or env_present),
                "key_fingerprint": row.key_fingerprint if row else ("ENV••••KEY" if env_present else ""),
                "key_source": "vault" if (row and row.encrypted_api_key) else ("env" if env_present else "none"),
                "status": status,  # unconfigured | configured | verified | error
                "is_enabled": row.is_enabled if row else True,
                "priority": row.priority if row else 10,
                "models": (row.discovered_models if (row and row.discovered_models) else catalog),
                "catalog_models": catalog,
                "last_latency_ms": row.last_latency_ms if row else None,
                "last_error": row.last_error if row else "",
                "last_checked_at": row.last_checked_at if row else None,
            }
        )
    return {"providers": items}


@router.put("/{provider_id}")
async def configure_provider(
    provider_id: str,
    payload: ProviderUpsertRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    adapter = provider_registry.get(provider_id)
    if not adapter:
        raise HTTPException(status_code=404, detail=f"Unknown provider '{provider_id}'.")

    row = (
        await db.execute(
            select(ProviderConnection).where(
                ProviderConnection.user_id == user.id,
                ProviderConnection.provider_id == provider_id,
            )
        )
    ).scalar_one_or_none()
    if not row:
        row = ProviderConnection(
            user_id=user.id,
            provider_id=provider_id,
            display_name=adapter.display_name,
            base_url=adapter.default_base_url,
            default_model=adapter.default_model,
            status="unconfigured",
        )
        db.add(row)

    if payload.api_key is not None:
        cleaned = payload.api_key.strip()
        if cleaned:
            row.encrypted_api_key = encrypt_secret(cleaned)
            row.key_fingerprint = mask_secret(cleaned)
            row.status = "configured"  # Explicitly distinct from "verified" until health check passes!
            row.last_error = ""
        else:
            row.encrypted_api_key = ""
            row.key_fingerprint = ""
            row.status = "unconfigured"
    if payload.base_url is not None:
        row.base_url = payload.base_url.strip() or adapter.default_base_url
        if not adapter.requires_api_key and row.status == "unconfigured":
            row.status = "configured"
    if payload.default_model is not None:
        row.default_model = payload.default_model.strip() or adapter.default_model
    if payload.is_enabled is not None:
        row.is_enabled = payload.is_enabled
    if payload.priority is not None:
        row.priority = payload.priority

    await db.commit()
    await db.refresh(row)
    await log_audit(db, user.id, "provider.configured", "provider", provider_id, details={"status": row.status, "has_key": bool(row.encrypted_api_key)})
    return {
        "provider_id": row.provider_id,
        "status": row.status,
        "key_fingerprint": row.key_fingerprint,
        "default_model": row.default_model,
        "base_url": row.base_url,
        "is_enabled": row.is_enabled,
        "priority": row.priority,
        "message": "Saved securely (encrypted at rest). Run Verify Connection to validate live API access.",
    }


@router.post("/{provider_id}/verify")
async def verify_provider(
    provider_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    adapter = provider_registry.get(provider_id)
    if not adapter:
        raise HTTPException(status_code=404, detail=f"Unknown provider '{provider_id}'.")

    row = (
        await db.execute(
            select(ProviderConnection).where(
                ProviderConnection.user_id == user.id,
                ProviderConnection.provider_id == provider_id,
            )
        )
    ).scalar_one_or_none()
    if not row:
        row = ProviderConnection(
            user_id=user.id,
            provider_id=provider_id,
            display_name=adapter.display_name,
            base_url=adapter.default_base_url,
            default_model=adapter.default_model,
        )
        db.add(row)
        await db.flush()

    settings = get_settings()
    env_keys = {
        "gemini": settings.gemini_api_key,
        "openai": settings.openai_api_key,
        "anthropic": settings.anthropic_api_key,
        "openrouter": settings.openrouter_api_key,
    }
    api_key = decrypt_secret(row.encrypted_api_key) if row.encrypted_api_key else env_keys.get(provider_id, "")
    health = await adapter.health_check(api_key=api_key, base_url=row.base_url or adapter.default_base_url)

    row.status = health.status
    row.last_latency_ms = health.latency_ms
    row.last_error = "" if health.healthy else health.message
    row.last_checked_at = datetime.now(timezone.utc)
    if health.discovered_models:
        row.discovered_models = health.discovered_models
    await db.commit()

    await log_audit(db, user.id, "provider.verified", "provider", provider_id, severity="info" if health.healthy else "warning", details={"healthy": health.healthy, "latency_ms": health.latency_ms})
    return {
        "provider_id": provider_id,
        "healthy": health.healthy,
        "status": health.status,
        "latency_ms": health.latency_ms,
        "message": health.message,
        "models_count": len(health.discovered_models),
        "discovered_models": health.discovered_models,
    }


@router.delete("/{provider_id}")
async def remove_provider_key(
    provider_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = (
        await db.execute(
            select(ProviderConnection).where(
                ProviderConnection.user_id == user.id,
                ProviderConnection.provider_id == provider_id,
            )
        )
    ).scalar_one_or_none()
    if row:
        await db.delete(row)
        await db.commit()
        await log_audit(db, user.id, "provider.deleted", "provider", provider_id, severity="warning")
    return {"ok": True, "provider_id": provider_id}
