from __future__ import annotations

import time
from typing import Any, Dict, List

import httpx

from app.providers.base import (
    BaseProviderAdapter,
    CompletionRequest,
    CompletionResponse,
    ModelInfo,
    ProviderError,
    ProviderHealth,
    estimate_cost,
    estimate_tokens_fallback,
)


class OpenRouterAdapter(BaseProviderAdapter):
    provider_id = "openrouter"
    display_name = "OpenRouter"
    description = "Unified gateway to 200+ open and frontier models through a single API key."
    requires_api_key = True
    default_base_url = "https://openrouter.ai/api/v1"
    default_model = "google/gemini-2.5-flash"
    docs_url = "https://openrouter.ai/docs"
    key_env_var = "OPENROUTER_API_KEY"

    def catalog_models(self) -> List[ModelInfo]:
        return [
            ModelInfo("google/gemini-2.5-flash", "Gemini 2.5 Flash (via OpenRouter)", "openrouter", 1048576, 0.15, 0.60, True, True, "fast", 0.87),
            ModelInfo("anthropic/claude-sonnet-4", "Claude Sonnet 4 (via OpenRouter)", "openrouter", 200000, 3.00, 15.00, True, True, "balanced", 0.96),
            ModelInfo("openai/gpt-4o-mini", "GPT-4o Mini (via OpenRouter)", "openrouter", 128000, 0.15, 0.60, False, True, "fast", 0.84),
            ModelInfo("deepseek/deepseek-r1", "DeepSeek R1", "openrouter", 128000, 0.55, 2.19, True, False, "balanced", 0.92),
            ModelInfo("meta-llama/llama-3.3-70b-instruct", "Llama 3.3 70B Instruct", "openrouter", 131072, 0.13, 0.40, False, True, "fast", 0.83),
        ]

    def _base(self, base_url: str) -> str:
        return (base_url or self.default_base_url).rstrip("/")

    async def discover_models(self, api_key: str, base_url: str = "") -> List[ModelInfo]:
        url = f"{self._base(base_url)}/models"
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=headers)
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"OpenRouter discovery failed ({resp.status_code}): {resp.text[:240]}",
                status_code=resp.status_code,
                retryable=resp.status_code in {429, 500, 502, 503},
            )
        models: List[ModelInfo] = []
        for item in resp.json().get("data", [])[:80]:
            mid = item.get("id", "")
            pricing = item.get("pricing") or {}
            try:
                in_cost = float(pricing.get("prompt", 0)) * 1_000_000
                out_cost = float(pricing.get("completion", 0)) * 1_000_000
            except (TypeError, ValueError):
                in_cost, out_cost = 0.0, 0.0
            models.append(
                ModelInfo(
                    id=mid,
                    name=item.get("name", mid),
                    provider_id="openrouter",
                    context_window=int(item.get("context_length") or 32768),
                    input_cost_per_1m=round(in_cost, 4),
                    output_cost_per_1m=round(out_cost, 4),
                    supports_reasoning="r1" in mid or "thinking" in mid or "o3" in mid,
                    supports_tools=True,
                    speed_tier="fast" if in_cost < 0.5 else ("quality" if in_cost >= 2.0 else "balanced"),
                    quality_score=0.92 if in_cost >= 2.0 else (0.85 if in_cost >= 0.3 else 0.78),
                )
            )
        return models or self.catalog_models()

    async def health_check(self, api_key: str, base_url: str = "") -> ProviderHealth:
        if not api_key:
            return ProviderHealth(self.provider_id, False, "unconfigured", message="No OpenRouter API key configured.")
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(f"{self._base(base_url)}/auth/key", headers={"Authorization": f"Bearer {api_key}"})
            if resp.status_code != 200:
                return ProviderHealth(
                    self.provider_id,
                    False,
                    "error",
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                    message=f"OpenRouter key verification failed ({resp.status_code}).",
                )
            models = await self.discover_models(api_key, base_url)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(
                provider_id=self.provider_id,
                healthy=True,
                status="verified",
                latency_ms=latency_ms,
                message=f"Connected and verified ({len(models)} models loaded).",
                discovered_models=[m.__dict__ for m in models],
            )
        except Exception as exc:
            return ProviderHealth(self.provider_id, False, "error", latency_ms=int((time.perf_counter() - t0) * 1000), message=str(exc))

    async def complete(self, request: CompletionRequest, api_key: str, base_url: str = "") -> CompletionResponse:
        if not api_key:
            raise ProviderError(self.provider_id, "OpenRouter API key is missing.", retryable=False)
        model_id = request.model or self.default_model
        url = f"{self._base(base_url)}/chat/completions"

        messages: List[Dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.extend(request.messages)

        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://github.com/swarm-ai-agent-studio",
            "X-Title": "SWARM AI Agent Orchestration Studio",
        }
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(request.timeout_seconds)) as client:
                resp = await client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(self.provider_id, f"OpenRouter request timed out after {request.timeout_seconds}s.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(self.provider_id, f"OpenRouter network error: {exc}", retryable=True) from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"OpenRouter API error ({resp.status_code}): {resp.text[:320]}",
                status_code=resp.status_code,
                retryable=resp.status_code in {429, 500, 502, 503, 504},
            )
        data = resp.json()
        choice = data.get("choices", [{}])[0]
        text = choice.get("message", {}).get("content", "") or ""
        usage = data.get("usage", {})
        prompt_tokens = int(usage.get("prompt_tokens") or estimate_tokens_fallback(str(messages)))
        completion_tokens = int(usage.get("completion_tokens") or estimate_tokens_fallback(text))
        total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))
        return CompletionResponse(
            content=text,
            provider_id=self.provider_id,
            model=data.get("model", model_id),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost(self.find_model_info(model_id), prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
        )
