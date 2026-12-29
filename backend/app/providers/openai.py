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


class OpenAIAdapter(BaseProviderAdapter):
    provider_id = "openai"
    display_name = "OpenAI"
    description = "GPT-4o, GPT-4.1, and o-series reasoning models via the OpenAI Chat Completions API."
    requires_api_key = True
    default_base_url = "https://api.openai.com/v1"
    default_model = "gpt-4o-mini"
    docs_url = "https://platform.openai.com/docs"
    key_env_var = "OPENAI_API_KEY"

    def catalog_models(self) -> List[ModelInfo]:
        return [
            ModelInfo("gpt-4o-mini", "GPT-4o Mini", "openai", 128000, 0.15, 0.60, False, True, "fast", 0.84),
            ModelInfo("gpt-4o", "GPT-4o", "openai", 128000, 2.50, 10.00, False, True, "quality", 0.93),
            ModelInfo("gpt-4.1-mini", "GPT-4.1 Mini", "openai", 1047576, 0.40, 1.60, False, True, "balanced", 0.88),
            ModelInfo("gpt-4.1", "GPT-4.1", "openai", 1047576, 2.00, 8.00, False, True, "quality", 0.95),
            ModelInfo("o3-mini", "o3-mini", "openai", 200000, 1.10, 4.40, True, True, "balanced", 0.92),
        ]

    def _base(self, base_url: str) -> str:
        return (base_url or self.default_base_url).rstrip("/")

    async def discover_models(self, api_key: str, base_url: str = "") -> List[ModelInfo]:
        if not api_key:
            return self.catalog_models()
        url = f"{self._base(base_url)}/models"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers={"Authorization": f"Bearer {api_key}"})
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"OpenAI model discovery failed ({resp.status_code}): {resp.text[:240]}",
                status_code=resp.status_code,
                retryable=resp.status_code in {429, 500, 502, 503},
            )
        known = {m.id: m for m in self.catalog_models()}
        discovered: List[ModelInfo] = []
        for item in resp.json().get("data", []):
            mid = item.get("id", "")
            if mid in known:
                discovered.append(known[mid])
            elif any(mid.startswith(p) for p in ("gpt-4", "gpt-5", "o1", "o3", "o4")):
                discovered.append(
                    ModelInfo(
                        id=mid,
                        name=mid,
                        provider_id="openai",
                        context_window=128000,
                        input_cost_per_1m=1.00,
                        output_cost_per_1m=4.00,
                        supports_reasoning=mid.startswith(("o1", "o3", "o4")),
                        supports_tools=True,
                        speed_tier="fast" if "mini" in mid else "quality",
                        quality_score=0.90 if "mini" not in mid else 0.84,
                    )
                )
        return discovered or self.catalog_models()

    async def health_check(self, api_key: str, base_url: str = "") -> ProviderHealth:
        if not api_key:
            return ProviderHealth(self.provider_id, False, "unconfigured", message="No OpenAI API key configured.")
        t0 = time.perf_counter()
        try:
            models = await self.discover_models(api_key, base_url)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(
                provider_id=self.provider_id,
                healthy=True,
                status="verified",
                latency_ms=latency_ms,
                message=f"Connected and verified ({len(models)} OpenAI models discovered).",
                discovered_models=[m.__dict__ for m in models],
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(self.provider_id, False, "error", latency_ms=latency_ms, message=str(exc))

    async def complete(self, request: CompletionRequest, api_key: str, base_url: str = "") -> CompletionResponse:
        if not api_key:
            raise ProviderError(self.provider_id, "OpenAI API key is missing.", retryable=False)
        model_id = request.model or self.default_model
        url = f"{self._base(base_url)}/chat/completions"

        messages: List[Dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.extend(request.messages)

        is_reasoning = model_id.startswith(("o1", "o3", "o4"))
        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": messages,
        }
        if is_reasoning:
            payload["max_completion_tokens"] = request.max_tokens
            if request.reasoning_level in {"low", "medium", "high"}:
                payload["reasoning_effort"] = request.reasoning_level
        else:
            payload["max_tokens"] = request.max_tokens
            payload["temperature"] = request.temperature
        if request.output_format == "json" and not is_reasoning:
            payload["response_format"] = {"type": "json_object"}

        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(request.timeout_seconds)) as client:
                resp = await client.post(url, headers={"Authorization": f"Bearer {api_key}"}, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(self.provider_id, f"OpenAI request timed out after {request.timeout_seconds}s.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(self.provider_id, f"OpenAI network error: {exc}", retryable=True) from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"OpenAI API error ({resp.status_code}): {resp.text[:320]}",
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
            raw_metadata={"finish_reason": choice.get("finish_reason")},
        )
