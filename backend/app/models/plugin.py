from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.user import new_id, utcnow


class PluginConnection(Base):
    __tablename__ = "plugin_connections"
    __table_args__ = (UniqueConstraint("user_id", "plugin_id", name="uq_user_plugin"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    plugin_id: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_custom_mcp: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mcp_endpoint: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    mcp_transport: Mapped[str] = mapped_column(String(32), default="http", nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="not_configured", nullable=False)
    encrypted_config: Mapped[str] = mapped_column(Text, default="", nullable=False)
    config_keys_set: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    custom_tools: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    permissions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    require_approval_for_writes: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    task_id: Mapped[str | None] = mapped_column(String(36), index=True)
    workflow_run_id: Mapped[str | None] = mapped_column(String(36), index=True)
    agent_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    plugin_id: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    tool_name: Mapped[str] = mapped_column(String(120), nullable=False)
    action_summary: Mapped[str] = mapped_column(Text, nullable=False)
    arguments: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), default="high", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True, nullable=False)  # pending | approved | rejected
    decision_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
