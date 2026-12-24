"""Application-owned identity and workspace records. No reporting tables are modified."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base


class Staff(Base):
    __tablename__ = "staff_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(256))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    roles: Mapped[list[str]] = mapped_column(JSON)
    allowed_cifs: Mapped[list[str]] = mapped_column(JSON)


class StaffSession(Base):
    __tablename__ = "staff_sessions"

    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    staff_id: Mapped[int] = mapped_column(
        ForeignKey("staff_accounts.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[int] = mapped_column(BigInteger, index=True)


class LoginThrottle(Base):
    __tablename__ = "staff_login_throttle"

    bucket: Mapped[str] = mapped_column(String(96), primary_key=True)
    expires_at: Mapped[int] = mapped_column(BigInteger, index=True)
    attempts: Mapped[int] = mapped_column(Integer)


class SavedConversation(Base):
    __tablename__ = "staff_conversations"
    __table_args__ = (Index("ix_conversations_owner", "staff_id", "demo", "updated_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff_accounts.id", ondelete="CASCADE"))
    demo: Mapped[bool] = mapped_column(Boolean)
    title: Mapped[str] = mapped_column(String(160))
    dashboard_id: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer)
    # Scope requirements accumulate even when a user moves the conversation to a new tab.
    cifs: Mapped[list[str]] = mapped_column(JSON)
    requires_bank: Mapped[bool] = mapped_column(Boolean)
    required_boards: Mapped[list[str]] = mapped_column(JSON, default=list)
    workspace: Mapped[dict[str, Any]] = mapped_column(JSON)
