import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, Identity, Index, Integer, Text, func, text
)
from sqlalchemy.dialects.postgresql import JSONB, ARRAY, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass


# Documents table
class Document(Base):
    
    __tablename__ = "documents"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed', 'retired')",
            name="documents_status_check",
        ), Index("documents_acl_idx", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid = True), primary_key = True)

    tenant_id: Mapped[str] = mapped_column(Text, nullable = False)

    title: Mapped[str] = mapped_column(Text, nullable = False)

    owner_sub: Mapped[str] = mapped_column(Text, nullable = False)

    allowed_groups: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable = False)

    s3_key: Mapped[str] = mapped_column(Text, nullable = False, unique = True)

    status: Mapped[str] = mapped_column(Text, nullable = False)

    current_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone = True), nullable = False, server_default = func.now(),
    )

    
# Feedback table
class Feedback(Base):
    __tablename__ = "feedback"
    
    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key = True)
    
    tenant_id: Mapped[str] = mapped_column(Text, nullable=False)
    
    actor: Mapped[str] = mapped_column(Text, nullable=False)
    
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    
    note: Mapped[str] = mapped_column(Text, nullable=False)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone = True), nullable = False, server_default = func.now())
    
    __table_args__ = (
    CheckConstraint("rating BETWEEN -1 AND 1", name = "feedback_rating_check",),
    )
    
# Audit events table
class AuditEvent(Base):

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key = True)

    actor: Mapped[str] = mapped_column(Text, nullable = False)

    tenant_id: Mapped[str] = mapped_column(Text, nullable = False)

    action: Mapped[str] = mapped_column(Text, nullable = False)

    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable = False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone = True), nullable = False, server_default = func.now()
    )

    __table_args__ = (
    Index("audit_tenant_time", "tenant_id", text("created_at DESC"),),
    )
    
# Approvals table
class Approval(Base):

    __tablename__ = "approvals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid = True), primary_key = True, server_default = text("gen_random_uuid()"),
    )

    tenant_id: Mapped[str] = mapped_column(Text, nullable = False)

    requester: Mapped[str] = mapped_column(Text, nullable = False)

    question: Mapped[str] = mapped_column(Text, nullable = False)

    status: Mapped[str] = mapped_column(Text, nullable = False, server_default = text("'pending'"))

    reviewer: Mapped[str | None] = mapped_column(Text, nullable = True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone = True), nullable = False, server_default = func.now(),
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone = True), nullable = True)

    __table_args__ = (
    Index("approvals_tenant_idx", "tenant_id", "status",),
    )

# Chat messages table
class ChatMessage(Base):

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key = True)

    tenant_id: Mapped[str] = mapped_column(Text, nullable = False)

    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid = True),nullable = False)

    role: Mapped[str] = mapped_column(Text, nullable = False)

    content: Mapped[str] = mapped_column(Text, nullable = False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone = True), nullable = False, server_default = func.now(),
    )

    __table_args__ = (
        CheckConstraint("role IN ('user', 'assistant')", name = "chat_messages_role_check"),
        Index("chat_messages_session_idx", "tenant_id", "conversation_id", text("id DESC"))
    )    
    
     
    
