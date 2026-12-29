from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "SWARM"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Security keys (stable dev defaults generated per runtime if unset)
    swarm_secret_key: str = ""
    swarm_encryption_key: str = ""
    access_token_expire_minutes: int = 1440

    # Database & Cache
    database_url: str = "sqlite+aiosqlite:///./data/swarm.db"
    redis_url: str = ""

    # Limits & storage
    upload_dir: str = "./data/uploads"
    max_upload_mb: int = 20
    default_task_timeout_seconds: int = 300
    default_task_budget_usd: float = 2.50
    max_subtasks_per_run: int = 10
    max_debate_rounds: int = 2
    rate_limit_requests_per_minute: int = 120

    # Optional env-level fallback provider keys
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    openrouter_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"

    # Optional search plugin keys
    tavily_api_key: str = ""
    serper_api_key: str = ""

    # Optional Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:3000/auth/google/callback"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ensure_dirs_and_keys(self) -> None:
        data_dir = Path("./data")
        data_dir.mkdir(parents=True, exist_ok=True)
        Path(self.upload_dir).mkdir(parents=True, exist_ok=True)

        # Persist locally generated dev keys so restarts keep encrypted keys readable
        key_file = data_dir / ".dev_keys"
        if not self.swarm_secret_key or not self.swarm_encryption_key:
            stored = {}
            if key_file.exists():
                for line in key_file.read_text().splitlines():
                    if "=" in line:
                        k, v = line.split("=", 1)
                        stored[k.strip()] = v.strip()
            if not self.swarm_secret_key:
                self.swarm_secret_key = stored.get("SWARM_SECRET_KEY") or secrets.token_urlsafe(48)
            if not self.swarm_encryption_key:
                self.swarm_encryption_key = stored.get("SWARM_ENCRYPTION_KEY") or secrets.token_urlsafe(48)
            if self.app_env == "development":
                try:
                    key_file.write_text(
                        f"SWARM_SECRET_KEY={self.swarm_secret_key}\n"
                        f"SWARM_ENCRYPTION_KEY={self.swarm_encryption_key}\n"
                    )
                    os.chmod(key_file, 0o600)
                except OSError:
                    pass


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs_and_keys()
    return settings
