from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.user import new_id, utcnow


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    template_id: Mapped[str | None] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(80), default="Specialist", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    capabilities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), default="auto", nullable=False)  # auto | gemini | openai | anthropic | openrouter | ollama
    model: Mapped[str] = mapped_column(String(180), default="auto", nullable=False)
    enabled_plugins: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    reasoning_level: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)  # low | medium | high
    temperature: Mapped[float] = mapped_column(Float, default=0.4, nullable=False)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2048, nullable=False)
    max_execution_seconds: Mapped[int] = mapped_column(Integer, default=90, nullable=False)
    budget_limit_usd: Mapped[float] = mapped_column(Float, default=0.50, nullable=False)
    memory_scope: Mapped[str] = mapped_column(String(32), default="project", nullable=False)  # none | task | agent | project
    output_format: Mapped[str] = mapped_column(String(32), default="markdown", nullable=False)  # markdown | json | structured_report | code
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    total_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    successful_runs: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
