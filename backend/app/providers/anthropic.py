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


class AnthropicAdapter(BaseProviderAdapter):
    provider_id = "anthropic"
    display_name = "Anthropic Claude"
    description = "Claude 4 Sonnet, Opus, and Haiku models via the native Anthropic Messages API."
    requires_api_key = True
    default_base_url = "https://api.anthropic.com/v1"
    default_model = "claude-sonnet-4-20250514"
    docs_url = "https://docs.anthropic.com/"
    key_env_var = "ANTHROPIC_API_KEY"

    def catalog_models(self) -> List[ModelInfo]:
        return [
            ModelInfo("claude-sonnet-4-20250514", "Claude Sonnet 4", "anthropic", 200000, 3.00, 15.00, True, True, "balanced", 0.96),
            ModelInfo("claude-opus-4-20250514", "Claude Opus 4", "anthropic", 200000, 15.00, 75.00, True, True, "quality", 0.98),
            ModelInfo("claude-3-5-haiku-20241022", "Claude 3.5 Haiku", "anthropic", 200000, 0.80, 4.00, False, True, "fast", 0.84),
        ]

    def _headers(self, api_key: str) -> Dict[str, str]:
        return {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

    def _base(self, base_url: str) -> str:
        return (base_url or self.default_base_url).rstrip("/")

    async def discover_models(self, api_key: str, base_url: str = "") -> List[ModelInfo]:
        if not api_key:
            return self.catalog_models()
        url = f"{self._base(base_url)}/models"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers=self._headers(api_key))
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"Anthropic model discovery failed ({resp.status_code}): {resp.text[:240]}",
                status_code=resp.status_code,
                retryable=resp.status_code in {429, 500, 502, 503, 529},
            )
        known = {m.id: m for m in self.catalog_models()}
        discovered: List[ModelInfo] = []
        for item in resp.json().get("data", []):
            mid = item.get("id", "")
            if mid in known:
                discovered.append(known[mid])
            else:
                discovered.append(
                    ModelInfo(
                        id=mid,
                        name=item.get("display_name", mid),
                        provider_id="anthropic",
                        context_window=200000,
                        input_cost_per_1m=3.00,
                        output_cost_per_1m=15.00,
                        supports_reasoning="sonnet-4" in mid or "opus" in mid or "3-7" in mid,
                        supports_tools=True,
                        speed_tier="fast" if "haiku" in mid else ("quality" if "opus" in mid else "balanced"),
                        quality_score=0.95 if "opus" in mid else (0.93 if "sonnet" in mid else 0.84),
                    )
                )
        return discovered or self.catalog_models()

    async def health_check(self, api_key: str, base_url: str = "") -> ProviderHealth:
        if not api_key:
            return ProviderHealth(self.provider_id, False, "unconfigured", message="No Anthropic API key configured.")
        t0 = time.perf_counter()
        try:
            models = await self.discover_models(api_key, base_url)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(
                provider_id=self.provider_id,
                healthy=True,
                status="verified",
                latency_ms=latency_ms,
                message=f"Connected and verified ({len(models)} Claude models discovered).",
                discovered_models=[m.__dict__ for m in models],
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(self.provider_id, False, "error", latency_ms=latency_ms, message=str(exc))

    async def complete(self, request: CompletionRequest, api_key: str, base_url: str = "") -> CompletionResponse:
        if not api_key:
            raise ProviderError(self.provider_id, "Anthropic API key is missing.", retryable=False)
        model_id = request.model or self.default_model
        url = f"{self._base(base_url)}/messages"

        messages = [
            {"role": "assistant" if m.get("role") == "assistant" else "user", "content": m.get("content", "")}
            for m in request.messages
        ]
        payload: Dict[str, Any] = {
            "model": model_id,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": messages,
        }
        if request.system_prompt:
            payload["system"] = request.system_prompt

        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(request.timeout_seconds)) as client:
                resp = await client.post(url, headers=self._headers(api_key), json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(self.provider_id, f"Anthropic request timed out after {request.timeout_seconds}s.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(self.provider_id, f"Anthropic network error: {exc}", retryable=True) from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"Anthropic API error ({resp.status_code}): {resp.text[:320]}",
                status_code=resp.status_code,
                retryable=resp.status_code in {429, 500, 502, 503, 529},
            )
        data = resp.json()
        blocks = data.get("content", [])
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = data.get("usage", {})
        prompt_tokens = int(usage.get("input_tokens") or estimate_tokens_fallback(request.system_prompt + str(messages)))
        completion_tokens = int(usage.get("output_tokens") or estimate_tokens_fallback(text))
        return CompletionResponse(
            content=text,
            provider_id=self.provider_id,
            model=data.get("model", model_id),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=estimate_cost(self.find_model_info(model_id), prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
            raw_metadata={"stop_reason": data.get("stop_reason")},
        )
