from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ModelInfo:
    id: str
    name: str
    provider_id: str
    context_window: int = 128000
    input_cost_per_1m: float = 0.0
    output_cost_per_1m: float = 0.0
    supports_reasoning: bool = False
    supports_tools: bool = True
    speed_tier: str = "balanced"  # fast | balanced | quality | local
    quality_score: float = 0.80  # relative capability tier 0..1


@dataclass
class CompletionRequest:
    model: str
    messages: List[Dict[str, str]]
    system_prompt: str = ""
    temperature: float = 0.4
    max_tokens: int = 2048
    reasoning_level: str = "medium"  # low | medium | high
    timeout_seconds: int = 90
    output_format: str = "markdown"


@dataclass
class CompletionResponse:
    content: str
    provider_id: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: int = 0
    raw_metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderHealth:
    provider_id: str
    healthy: bool
    status: str  # verified | configured | error | unconfigured
    latency_ms: Optional[int] = None
    message: str = ""
    discovered_models: List[Dict[str, Any]] = field(default_factory=list)


class ProviderError(Exception):
    def __init__(self, provider_id: str, message: str, status_code: Optional[int] = None, retryable: bool = False) -> None:
        super().__init__(message)
        self.provider_id = provider_id
        self.message = message
        self.status_code = status_code
        self.retryable = retryable


def estimate_cost(model_info: Optional[ModelInfo], prompt_tokens: int, completion_tokens: int) -> float:
    if not model_info:
        # Conservative fallback estimate if model is newly discovered
        return round((prompt_tokens * 0.50 + completion_tokens * 1.50) / 1_000_000, 6)
    cost = (prompt_tokens * model_info.input_cost_per_1m + completion_tokens * model_info.output_cost_per_1m) / 1_000_000
    return round(cost, 6)


def estimate_tokens_fallback(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


class BaseProviderAdapter(ABC):
    provider_id: str = ""
    display_name: str = ""
    description: str = ""
    requires_api_key: bool = True
    default_base_url: str = ""
    default_model: str = ""
    docs_url: str = ""
    key_env_var: str = ""

    @abstractmethod
    def catalog_models(self) -> List[ModelInfo]:
        raise NotImplementedError

    def find_model_info(self, model_id: str) -> Optional[ModelInfo]:
        for m in self.catalog_models():
            if m.id == model_id:
                return m
        return None

    @abstractmethod
    async def health_check(self, api_key: str, base_url: str = "") -> ProviderHealth:
        raise NotImplementedError

    @abstractmethod
    async def discover_models(self, api_key: str, base_url: str = "") -> List[ModelInfo]:
        raise NotImplementedError

    @abstractmethod
    async def complete(self, request: CompletionRequest, api_key: str, base_url: str = "") -> CompletionResponse:
        raise NotImplementedError
