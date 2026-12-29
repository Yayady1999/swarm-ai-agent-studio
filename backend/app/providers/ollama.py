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
    estimate_tokens_fallback,
)


class OllamaAdapter(BaseProviderAdapter):
    provider_id = "ollama"
    display_name = "Ollama (Local)"
    description = "Run local open-weight models privately with zero API token costs via Ollama."
    requires_api_key = False
    default_base_url = "http://localhost:11434"
    default_model = "llama3.2"
    docs_url = "https://github.com/ollama/ollama/blob/main/docs/api.md"
    key_env_var = "OLLAMA_BASE_URL"

    def catalog_models(self) -> List[ModelInfo]:
        return [
            ModelInfo("llama3.2", "Llama 3.2 (Local)", "ollama", 131072, 0.0, 0.0, False, True, "local", 0.78),
            ModelInfo("qwen2.5-coder:7b", "Qwen 2.5 Coder 7B (Local)", "ollama", 32768, 0.0, 0.0, False, True, "local", 0.81),
            ModelInfo("deepseek-r1:8b", "DeepSeek R1 8B (Local)", "ollama", 65536, 0.0, 0.0, True, False, "local", 0.80),
            ModelInfo("mistral", "Mistral 7B (Local)", "ollama", 32768, 0.0, 0.0, False, True, "local", 0.74),
        ]

    def _base(self, base_url: str) -> str:
        return (base_url or self.default_base_url).rstrip("/")

    async def discover_models(self, api_key: str, base_url: str = "") -> List[ModelInfo]:
        url = f"{self._base(base_url)}/api/tags"
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(url)
        if resp.status_code != 200:
            raise ProviderError(self.provider_id, f"Ollama /api/tags returned {resp.status_code}.", status_code=resp.status_code)
        models: List[ModelInfo] = []
        for item in resp.json().get("models", []):
            name = item.get("name", "")
            models.append(
                ModelInfo(
                    id=name,
                    name=f"{name} (Local)",
                    provider_id="ollama",
                    context_window=32768,
                    input_cost_per_1m=0.0,
                    output_cost_per_1m=0.0,
                    supports_reasoning="r1" in name or "think" in name,
                    supports_tools=True,
                    speed_tier="local",
                    quality_score=0.78,
                )
            )
        return models

    async def health_check(self, api_key: str, base_url: str = "") -> ProviderHealth:
        t0 = time.perf_counter()
        try:
            models = await self.discover_models(api_key, base_url)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(
                provider_id=self.provider_id,
                healthy=True,
                status="verified",
                latency_ms=latency_ms,
                message=f"Ollama daemon reachable ({len(models)} local models installed)." if models else "Ollama reachable, but no models pulled yet (`ollama pull llama3.2`).",
                discovered_models=[m.__dict__ for m in models],
            )
        except Exception as exc:
            return ProviderHealth(
                provider_id=self.provider_id,
                healthy=False,
                status="error",
                latency_ms=int((time.perf_counter() - t0) * 1000),
                message=f"Cannot reach Ollama at {self._base(base_url)}: {exc}",
            )

    async def complete(self, request: CompletionRequest, api_key: str, base_url: str = "") -> CompletionResponse:
        model_id = request.model or self.default_model
        url = f"{self._base(base_url)}/api/chat"
        messages: List[Dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.extend(request.messages)
        payload: Dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "stream": False,
            "options": {"temperature": request.temperature, "num_predict": request.max_tokens},
        }
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(request.timeout_seconds)) as client:
                resp = await client.post(url, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(self.provider_id, f"Ollama request timed out after {request.timeout_seconds}s.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(self.provider_id, f"Ollama unreachable: {exc}", retryable=False) from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            raise ProviderError(self.provider_id, f"Ollama API error ({resp.status_code}): {resp.text[:240]}", status_code=resp.status_code)
        data = resp.json()
        text = data.get("message", {}).get("content", "")
        prompt_tokens = int(data.get("prompt_eval_count") or estimate_tokens_fallback(str(messages)))
        completion_tokens = int(data.get("eval_count") or estimate_tokens_fallback(text))
        return CompletionResponse(
            content=text,
            provider_id=self.provider_id,
            model=data.get("model", model_id),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            estimated_cost_usd=0.0,
            latency_ms=latency_ms,
        )
