from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Claim(Base):
    __tablename__ = "claims"

    claim_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    policy_number: Mapped[str] = mapped_column(String(64), index=True)
    policy_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    network: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)

    decision: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    payable_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_billed: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    extracted_fields: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    fraud_flags: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    policy_citations: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    soap_sync_status: Mapped[str] = mapped_column(String(24), default="pending")
    soap_idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    pages: Mapped[list["DocumentPage"]] = relationship(back_populates="claim", cascade="all, delete-orphan")
    line_items: Mapped[list["LineItemRecord"]] = relationship(back_populates="claim", cascade="all, delete-orphan")


class DocumentPage(Base):
    __tablename__ = "document_pages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    page_number: Mapped[int] = mapped_column(Integer, default=1)
    doc_type: Mapped[str] = mapped_column(String(32), default="other")
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True)
    phash: Mapped[str] = mapped_column(String(64), index=True)
    raw_ocr_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    claim: Mapped["Claim"] = relationship(back_populates="pages")


class LineItemRecord(Base):
    __tablename__ = "line_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.claim_id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(String(512))
    category: Mapped[str] = mapped_column(String(32), default="other")
    billed_amount: Mapped[float] = mapped_column(Float, default=0.0)
    payable_amount: Mapped[float] = mapped_column(Float, default=0.0)
    deduction_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    policy_clause_ref: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    source_file: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_page: Mapped[int] = mapped_column(Integer, default=1)

    claim: Mapped["Claim"] = relationship(back_populates="line_items")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(String(64), index=True)
    actor_type: Mapped[str] = mapped_column(String(24), default="system")
    actor_id: Mapped[str] = mapped_column(String(64), default="sh-copilot")
    action: Mapped[str] = mapped_column(String(64))
    previous_state: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    new_state: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
