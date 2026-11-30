"""Portable relational schema. Record age is separate from future work status."""
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, JSON,
    Numeric, String, Table, Column, Text, Float, Boolean,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from app.types import ExactAmount


def utc_now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


user_roles = Table(
    "user_roles", Base.metadata,
    Column("user_id", ForeignKey("users.id"), primary_key=True),
    Column("role_id", ForeignKey("roles.id"), primary_key=True),
)


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name_en: Mapped[str] = mapped_column(String(200))
    name_ar: Mapped[str] = mapped_column(String(200))


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    permissions: Mapped[list] = mapped_column(JSON, default=list)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_subject: Mapped[str] = mapped_column(String(255), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"))
    # Identity provider integration comes later; no default/shared passwords.


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint("total_rows >= 0 AND approved_rows >= 0 AND processed_rows >= 0"),
        CheckConstraint("priority_rows >= 0 AND other_error_rows >= 0"),
        CheckConstraint("approved_rows + processed_rows = total_rows"),
        CheckConstraint("priority_rows + other_error_rows = processed_rows"),
        Index("ix_batches_receipt", "sha256"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    source_filename: Mapped[str] = mapped_column(String(255))
    source_format: Mapped[str] = mapped_column(String(16))
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    uploaded_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    total_rows: Mapped[int] = mapped_column(Integer)
    approved_rows: Mapped[int] = mapped_column(Integer)
    processed_rows: Mapped[int] = mapped_column(Integer)
    priority_rows: Mapped[int] = mapped_column(Integer)
    other_error_rows: Mapped[int] = mapped_column(Integer)
    scheduled_dates: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    # NULL for pre-amendment batches: no fabricated historical timing/ranges.
    transaction_date_start: Mapped[Optional[date]] = mapped_column(Date)
    transaction_date_end: Mapped[Optional[date]] = mapped_column(Date)
    processing_seconds: Mapped[Optional[float]] = mapped_column(Float)
    legacy_import: Mapped[bool] = mapped_column(Boolean, default=False, server_default='0')
    historical_import: Mapped[bool] = mapped_column(Boolean, default=False, server_default='0')
    # Existing counters describe the input file; subtract skipped counts for inserted rows.
    only_new_rows: Mapped[bool] = mapped_column(Boolean, default=False, server_default='0')
    skipped_rows: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    skipped_priority_rows: Mapped[int] = mapped_column(Integer, default=0, server_default='0')


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("record_age IN ('NEW','HISTORICAL')"),
        CheckConstraint("workflow IN ('PRIORITY','OTHER')"),
        CheckConstraint("workflow IN ('PRIORITY', 'OTHER')"),
        Index("ix_transactions_date", "transaction_date"),
        Index("ix_transactions_code_age", "error_code", "record_age"),
        Index("ix_transactions_batch", "batch_id"),
        Index("ix_transactions_order", "order_id"),
        Index("ix_transactions_rrn", "rrn"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[str] = mapped_column(Text)
    rrn: Mapped[str] = mapped_column(Text)
    amount_raw: Mapped[str] = mapped_column(Text)
    transaction_amount: Mapped[Optional[Decimal]] = mapped_column(ExactAmount())
    transaction_date: Mapped[Optional[date]] = mapped_column(Date)
    transaction_date_raw: Mapped[str] = mapped_column(Text)
    transaction_type: Mapped[str] = mapped_column(Text)
    gateway_response: Mapped[str] = mapped_column(Text)
    acquirer_response_code: Mapped[str] = mapped_column(Text)
    error_code: Mapped[str] = mapped_column(String(255))
    workflow: Mapped[str] = mapped_column(String(16))
    record_age: Mapped[str] = mapped_column(String(16))
    batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id"))
    source_row: Mapped[int] = mapped_column(Integer)
    source_sheet: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    # Reserved only: phase 1 deliberately exposes no manual status update.
    status: Mapped[Optional[str]] = mapped_column(String(32))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    updated_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    assigned_department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"))
    resolution_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class ApplicationState(Base):
    __tablename__ = "application_state"
    __table_args__ = (CheckConstraint("id = 1"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    active_batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("import_batches.id"))
    generation: Mapped[int] = mapped_column(Integer, default=0)


class AuditEvent(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    action: Mapped[str] = mapped_column(String(64))
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("import_batches.id"))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class ImportPreview(Base):
    __tablename__ = "import_previews"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    owner_hash: Mapped[str] = mapped_column(String(64), index=True)
    import_kind: Mapped[str] = mapped_column(String(32), default='source', server_default='source')
    only_new_rows: Mapped[bool] = mapped_column(Boolean, default=False, server_default='0')
    source_filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    batch_id: Mapped[Optional[int]] = mapped_column(ForeignKey("import_batches.id"))


class ExportEvent(Base):
    __tablename__ = "export_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    export_type: Mapped[str] = mapped_column(String(16))
    exported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    exported_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"))
    row_count: Mapped[int] = mapped_column(Integer)
    sheet_count: Mapped[int] = mapped_column(Integer)
    date_start: Mapped[Optional[date]] = mapped_column(Date)
    date_end: Mapped[Optional[date]] = mapped_column(Date)
    filters: Mapped[dict] = mapped_column(JSON, default=dict)
