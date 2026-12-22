import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


APPLICATION_STATUSES = (
    "draft",
    "submitted",
    "expert_review",
    "revision",
    "back_office_review",
    "approved",
    "rejected",
    "issued",
    "cancelled",
)


class CreditApplication(Base):
    __tablename__ = "credit_applications"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft','submitted','expert_review','revision',"
            "'back_office_review','approved','rejected','issued','cancelled')",
            name="ck_credit_applications_status",
        ),
        CheckConstraint("expert_result IN ('pending','approved','rejected','revision_requested')", name="ck_expert_result"),
        CheckConstraint("security_result IN ('pending','passed','rejected')", name="ck_security_result"),
        CheckConstraint("requested_amount > 0", name="ck_requested_amount_positive"),
        CheckConstraint("monthly_income > 0", name="ck_monthly_income_positive"),
        CheckConstraint("monthly_obligations >= 0", name="ck_monthly_obligations_nonnegative"),
        CheckConstraint("term_months BETWEEN 3 AND 120", name="ck_term_months_range"),
        Index("ix_credit_applications_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    applicant_name: Mapped[str] = mapped_column(String(200), nullable=False)
    applicant_email: Mapped[str] = mapped_column(String(254), nullable=False)
    requested_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    term_months: Mapped[int] = mapped_column(Integer, nullable=False)
    monthly_income: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    monthly_obligations: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False, default=Decimal("0"))
    purpose: Mapped[str] = mapped_column(String(500), nullable=False)
    employment_type: Mapped[str] = mapped_column(String(80), nullable=False)
    credit_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expert_result: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    security_result: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    approved_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    history: Mapped[list["CreditApplicationHistory"]] = relationship(
        back_populates="application", cascade="all, delete-orphan", order_by="CreditApplicationHistory.occurred_at"
    )


class CreditApplicationHistory(Base):
    __tablename__ = "credit_application_history"
    __table_args__ = (Index("ix_credit_application_history_application_id", "credit_application_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    credit_application_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("credit_applications.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

    application: Mapped[CreditApplication] = relationship(back_populates="history")
