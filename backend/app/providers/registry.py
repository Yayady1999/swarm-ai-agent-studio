from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import decrypt_secret
from app.models.provider import ProviderConnection
from app.providers.anthropic import AnthropicAdapter
from app.providers.base import (
    BaseProviderAdapter,
    CompletionRequest,
    CompletionResponse,
    ModelInfo,
    ProviderError,
)
from app.providers.gemini import GeminiAdapter
from app.providers.ollama import OllamaAdapter
from app.providers.openai import OpenAIAdapter
from app.providers.openrouter import OpenRouterAdapter


class ProviderRegistry:
    """Extensible registry: adding a new provider only requires registering a BaseProviderAdapter."""

    def __init__(self) -> None:
        self._adapters: Dict[str, BaseProviderAdapter] = {}

    def register(self, adapter: BaseProviderAdapter) -> None:
        self._adapters[adapter.provider_id] = adapter

    def get(self, provider_id: str) -> Optional[BaseProviderAdapter]:
        return self._adapters.get(provider_id)

    def list_adapters(self) -> List[BaseProviderAdapter]:
        return list(self._adapters.values())


provider_registry = ProviderRegistry()
provider_registry.register(GeminiAdapter())
provider_registry.register(OpenAIAdapter())
provider_registry.register(AnthropicAdapter())
provider_registry.register(OpenRouterAdapter())
provider_registry.register(OllamaAdapter())


@dataclass
class ResolvedProvider:
    provider_id: str
    model: str
    api_key: str
    base_url: str
    reason: str
    adapter: BaseProviderAdapter
    is_verified: bool


async def get_available_providers(db: AsyncSession, user_id: str) -> List[ResolvedProvider]:
    """Return user's enabled, usable providers ordered by priority (verified first)."""
    settings = get_settings()
    rows = (
        await db.execute(
            select(ProviderConnection)
            .where(ProviderConnection.user_id == user_id, ProviderConnection.is_enabled.is_(True))
            .order_by(ProviderConnection.priority.asc())
        )
    ).scalars().all()

    by_pid = {r.provider_id: r for r in rows}
    resolved: List[ResolvedProvider] = []

    env_keys = {
        "gemini": settings.gemini_api_key,
        "openai": settings.openai_api_key,
        "anthropic": settings.anthropic_api_key,
        "openrouter": settings.openrouter_api_key,
    }

    # First include configured DB rows
    for row in rows:
        adapter = provider_registry.get(row.provider_id)
        if not adapter:
            continue
        api_key = ""
        if row.encrypted_api_key:
            try:
                api_key = decrypt_secret(row.encrypted_api_key)
            except ValueError:
                continue
        elif env_keys.get(row.provider_id):
            api_key = env_keys[row.provider_id]

        if adapter.requires_api_key and not api_key:
            continue
        if not adapter.requires_api_key and row.status not in {"verified", "configured"}:
            continue

        resolved.append(
            ResolvedProvider(
                provider_id=row.provider_id,
                model=row.default_model or adapter.default_model,
                api_key=api_key,
                base_url=row.base_url or adapter.default_base_url,
                reason="Configured in Provider Vault",
                adapter=adapter,
                is_verified=(row.status == "verified"),
            )
        )

    # Also expose environment-level keys not yet saved in DB
    for pid, key_val in env_keys.items():
        if key_val and pid not in by_pid:
            adapter = provider_registry.get(pid)
            if adapter:
                resolved.append(
                    ResolvedProvider(
                        provider_id=pid,
                        model=adapter.default_model,
                        api_key=key_val,
                        base_url=adapter.default_base_url,
                        reason="Configured via server environment variable",
                        adapter=adapter,
                        is_verified=False,
                    )
                )

    # Sort verified providers before merely configured ones, preserving user priority
    resolved.sort(key=lambda r: (0 if r.is_verified else 1))
    return resolved


def estimate_task_complexity(prompt: str, role: str = "") -> str:
    text = f"{prompt} {role}".lower()
    score = 0
    if len(prompt) > 300:
        score += 2
    elif len(prompt) > 120:
        score += 1
    high_signals = [
        "architect", "security audit", "compare", "evaluate", "research",
        "multi-step", "strategy", "financial", "benchmark", "formal",
        "critic", "judge", "debate", "trade-off", "tradeoff", "synthesize",
    ]
    score += sum(1 for kw in high_signals if kw in text)
    if score >= 3:
        return "high"
    if score >= 1:
        return "medium"
    return "low"


def _score_model_for_task(
    model: ModelInfo,
    complexity: str,
    preference: str,
    budget_limit_usd: float,
    is_verified: bool,
) -> Tuple[float, str]:
    score = 0.0
    reasons: List[str] = []

    if is_verified:
        score += 2.0
        reasons.append("verified health")

    avg_cost = (model.input_cost_per_1m + model.output_cost_per_1m) / 2.0
    cost_factor = 1.0 / (1.0 + avg_cost / 3.0)

    if preference == "fast":
        score += (3.0 if model.speed_tier in {"fast", "local"} else 0.5) + cost_factor * 2.0
        reasons.append("optimized for low latency & cost")
    elif preference == "quality":
        score += model.quality_score * 5.0 + (1.0 if model.supports_reasoning else 0.0)
        reasons.append("prioritized highest capability tier")
    elif preference == "local":
        score += 6.0 if model.provider_id == "ollama" else 0.0
        reasons.append("local privacy-first preference")
    else:  # auto / balanced
        if complexity == "high":
            score += model.quality_score * 4.2 + (1.1 if model.supports_reasoning else 0.0) + cost_factor * 1.2
            reasons.append("high-complexity task matched to reasoning/quality model")
        elif complexity == "medium":
            score += model.quality_score * 3.0 + cost_factor * 2.4
            reasons.append("balanced quality-to-cost routing")
        else:
            score += cost_factor * 3.5 + (1.5 if model.speed_tier == "fast" else 0.5)
            reasons.append("lightweight task routed to fast, economical model")

    if budget_limit_usd < 0.25 and avg_cost > 4.0:
        score -= 2.5
        reasons.append("penalized due to tight budget cap")

    return score, "; ".join(reasons)


async def route_model(
    db: AsyncSession,
    user_id: str,
    prompt: str,
    role: str = "",
    preferred_provider: str = "auto",
    preferred_model: str = "auto",
    model_preference: str = "auto",
    budget_limit_usd: float = 2.50,
) -> Optional[ResolvedProvider]:
    """Intelligent Model Router choosing the best available provider/model with transparent reasoning."""
    available = await get_available_providers(db, user_id)
    if not available:
        return None

    # Honor explicit provider + model override if available
    if preferred_provider and preferred_provider != "auto":
        for candidate in available:
            if candidate.provider_id == preferred_provider:
                chosen_model = (
                    preferred_model
                    if (preferred_model and preferred_model != "auto")
                    else candidate.model
                )
                return ResolvedProvider(
                    provider_id=candidate.provider_id,
                    model=chosen_model,
                    api_key=candidate.api_key,
                    base_url=candidate.base_url,
                    reason=f"Explicit override selected {candidate.provider_id}:{chosen_model}",
                    adapter=candidate.adapter,
                    is_verified=candidate.is_verified,
                )

    complexity = estimate_task_complexity(prompt, role)
    best: Optional[ResolvedProvider] = None
    best_score = -999.0

    for candidate in available:
        models = candidate.adapter.catalog_models()
        # Ensure candidate's configured default model is evaluated
        if not any(m.id == candidate.model for m in models):
            models = [
                ModelInfo(
                    id=candidate.model,
                    name=candidate.model,
                    provider_id=candidate.provider_id,
                    input_cost_per_1m=0.5,
                    output_cost_per_1m=1.5,
                    speed_tier="balanced",
                    quality_score=0.82,
                ),
                *models,
            ]
        for m in models:
            score, reason = _score_model_for_task(m, complexity, model_preference, budget_limit_usd, candidate.is_verified)
            if m.id == candidate.model:
                score += 0.35
            if score > best_score:
                best_score = score
                best = ResolvedProvider(
                    provider_id=candidate.provider_id,
                    model=m.id,
                    api_key=candidate.api_key,
                    base_url=candidate.base_url,
                    reason=f"Router ({complexity} complexity): {reason}",
                    adapter=candidate.adapter,
                    is_verified=candidate.is_verified,
                )
    return best


async def invoke_with_fallback(
    db: AsyncSession,
    user_id: str,
    primary: ResolvedProvider,
    request: CompletionRequest,
    max_retries: int = 2,
) -> Tuple[CompletionResponse, int, List[str]]:
    """Invoke primary provider with exponential backoff retries and graceful fallback across available providers."""
    available = await get_available_providers(db, user_id)
    chain: List[ResolvedProvider] = [primary] + [p for p in available if p.provider_id != primary.provider_id]

    total_retries = 0
    errors: List[str] = []

    for candidate in chain:
        req = CompletionRequest(
            model=request.model if candidate.provider_id == primary.provider_id else candidate.model,
            messages=request.messages,
            system_prompt=request.system_prompt,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            reasoning_level=request.reasoning_level,
            timeout_seconds=request.timeout_seconds,
            output_format=request.output_format,
        )
        for attempt in range(max_retries + 1):
            try:
                response = await candidate.adapter.complete(req, candidate.api_key, candidate.base_url)
                if candidate.provider_id != primary.provider_id:
                    response.raw_metadata["fallback_from"] = f"{primary.provider_id}:{primary.model}"
                    response.raw_metadata["fallback_errors"] = errors
                return response, total_retries, errors
            except ProviderError as exc:
                errors.append(f"{candidate.provider_id}:{req.model} -> {exc.message}")
                if exc.retryable and attempt < max_retries:
                    total_retries += 1
                    await asyncio.sleep(0.5 * (2 ** attempt))
                    continue
                break
            except Exception as exc:
                errors.append(f"{candidate.provider_id}:{req.model} -> {exc}")
                break

    raise ProviderError(primary.provider_id, "All configured AI providers failed: " + " | ".join(errors[-3:]), retryable=False)
