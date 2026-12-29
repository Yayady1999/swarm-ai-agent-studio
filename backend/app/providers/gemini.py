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


class GeminiAdapter(BaseProviderAdapter):
    provider_id = "gemini"
    display_name = "Google Gemini"
    description = "Google's multimodal & reasoning models via the native Gemini REST API."
    requires_api_key = True
    default_base_url = "https://generativelanguage.googleapis.com/v1beta"
    default_model = "gemini-2.5-flash"
    docs_url = "https://ai.google.dev/gemini-api/docs"
    key_env_var = "GEMINI_API_KEY"

    def catalog_models(self) -> List[ModelInfo]:
        return [
            ModelInfo("gemini-2.5-flash", "Gemini 2.5 Flash", "gemini", 1_048_576, 0.15, 0.60, True, True, "fast", 0.87),
            ModelInfo("gemini-2.5-pro", "Gemini 2.5 Pro", "gemini", 1_048_576, 1.25, 10.00, True, True, "quality", 0.96),
            ModelInfo("gemini-2.0-flash", "Gemini 2.0 Flash", "gemini", 1_048_576, 0.10, 0.40, False, True, "fast", 0.82),
            ModelInfo("gemini-2.0-flash-lite", "Gemini 2.0 Flash-Lite", "gemini", 1_048_576, 0.075, 0.30, False, True, "fast", 0.76),
        ]

    def _base(self, base_url: str) -> str:
        return (base_url or self.default_base_url).rstrip("/")

    async def discover_models(self, api_key: str, base_url: str = "") -> List[ModelInfo]:
        if not api_key:
            return self.catalog_models()
        url = f"{self._base(base_url)}/models"
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, params={"key": api_key})
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"Gemini model discovery failed ({resp.status_code}): {resp.text[:240]}",
                status_code=resp.status_code,
                retryable=resp.status_code >= 500 or resp.status_code == 429,
            )
        known = {m.id: m for m in self.catalog_models()}
        discovered: List[ModelInfo] = []
        for item in resp.json().get("models", []):
            methods = item.get("supportedGenerationMethods", [])
            if "generateContent" not in methods:
                continue
            raw_name = item.get("name", "")
            model_id = raw_name.replace("models/", "")
            if not model_id.startswith("gemini"):
                continue
            if model_id in known:
                discovered.append(known[model_id])
            else:
                discovered.append(
                    ModelInfo(
                        id=model_id,
                        name=item.get("displayName", model_id),
                        provider_id="gemini",
                        context_window=int(item.get("inputTokenLimit", 128000)),
                        input_cost_per_1m=0.30,
                        output_cost_per_1m=1.20,
                        supports_reasoning="pro" in model_id or "2.5" in model_id or "thinking" in model_id,
                        supports_tools=True,
                        speed_tier="quality" if "pro" in model_id else "fast",
                        quality_score=0.90 if "pro" in model_id else 0.80,
                    )
                )
        return discovered or self.catalog_models()

    async def health_check(self, api_key: str, base_url: str = "") -> ProviderHealth:
        if not api_key:
            return ProviderHealth(self.provider_id, False, "unconfigured", message="No Gemini API key configured.")
        t0 = time.perf_counter()
        try:
            models = await self.discover_models(api_key, base_url)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(
                provider_id=self.provider_id,
                healthy=True,
                status="verified",
                latency_ms=latency_ms,
                message=f"Connected and verified ({len(models)} Gemini models discovered).",
                discovered_models=[m.__dict__ for m in models],
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            return ProviderHealth(
                provider_id=self.provider_id,
                healthy=False,
                status="error",
                latency_ms=latency_ms,
                message=str(exc),
            )

    async def complete(self, request: CompletionRequest, api_key: str, base_url: str = "") -> CompletionResponse:
        if not api_key:
            raise ProviderError(self.provider_id, "Gemini API key is missing.", retryable=False)
        model_id = (request.model or self.default_model).replace("models/", "")
        url = f"{self._base(base_url)}/models/{model_id}:generateContent"

        contents: List[Dict[str, Any]] = []
        for msg in request.messages:
            role = "model" if msg.get("role") == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": msg.get("content", "")}]})

        generation_config: Dict[str, Any] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_tokens,
        }
        if request.output_format == "json":
            generation_config["responseMimeType"] = "application/json"
        if "2.5" in model_id and request.reasoning_level in {"low", "medium", "high"}:
            budget_map = {"low": 512, "medium": 1024, "high": 4096}
            generation_config["thinkingConfig"] = {"thinkingBudget": budget_map[request.reasoning_level]}

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": generation_config,
        }
        if request.system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": request.system_prompt}]}

        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=float(request.timeout_seconds)) as client:
                resp = await client.post(url, params={"key": api_key}, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError(self.provider_id, f"Gemini request timed out after {request.timeout_seconds}s.", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(self.provider_id, f"Gemini network error: {exc}", retryable=True) from exc

        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code != 200:
            raise ProviderError(
                self.provider_id,
                f"Gemini API error ({resp.status_code}): {resp.text[:320]}",
                status_code=resp.status_code,
                retryable=resp.status_code in {429, 500, 502, 503, 504},
            )

        data = resp.json()
        candidates = data.get("candidates", [])
        if not candidates:
            block_reason = data.get("promptFeedback", {}).get("blockReason", "empty response")
            raise ProviderError(self.provider_id, f"Gemini returned no candidates ({block_reason}).", retryable=False)

        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text:
            text = "".join(p.get("text", "") for p in parts)

        usage = data.get("usageMetadata", {})
        prompt_tokens = int(usage.get("promptTokenCount") or estimate_tokens_fallback(request.system_prompt + " ".join(m.get("content", "") for m in request.messages)))
        completion_tokens = int(usage.get("candidatesTokenCount") or estimate_tokens_fallback(text))
        total_tokens = int(usage.get("totalTokenCount") or (prompt_tokens + completion_tokens))
        model_info = self.find_model_info(model_id)

        return CompletionResponse(
            content=text,
            provider_id=self.provider_id,
            model=model_id,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=estimate_cost(model_info, prompt_tokens, completion_tokens),
            latency_ms=latency_ms,
            raw_metadata={"finish_reason": candidates[0].get("finishReason")},
        )
