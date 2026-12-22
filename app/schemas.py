from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreditApplicationCreate(BaseModel):
    applicant_name: str = Field(min_length=2, max_length=200)
    applicant_email: str = Field(min_length=5, max_length=254)
    requested_amount: Decimal = Field(gt=0, le=10_000_000)
    term_months: int = Field(ge=3, le=120)
    monthly_income: Decimal = Field(gt=0, le=100_000_000)
    monthly_obligations: Decimal = Field(default=Decimal("0"), ge=0, le=100_000_000)
    purpose: str = Field(min_length=5, max_length=500)
    employment_type: str = Field(min_length=2, max_length=80)

    @field_validator("applicant_email")
    @classmethod
    def validate_email_shape(cls, value: str) -> str:
        if "@" not in value or "." not in value.rsplit("@", 1)[-1]:
            raise ValueError("Укажите корректный адрес электронной почты")
        return value


class ActionRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)
    credit_score: int | None = Field(default=None, ge=300, le=850)
    approved_amount: Decimal | None = Field(default=None, gt=0, le=10_000_000)

    # Fields that the client may correct when resubmitting an application in revision.
    applicant_name: str | None = Field(default=None, min_length=2, max_length=200)
    applicant_email: str | None = Field(default=None, min_length=5, max_length=254)
    requested_amount: Decimal | None = Field(default=None, gt=0, le=10_000_000)
    term_months: int | None = Field(default=None, ge=3, le=120)
    monthly_income: Decimal | None = Field(default=None, gt=0, le=100_000_000)
    monthly_obligations: Decimal | None = Field(default=None, ge=0, le=100_000_000)
    purpose: str | None = Field(default=None, min_length=5, max_length=500)
    employment_type: str | None = Field(default=None, min_length=2, max_length=80)

    @field_validator("applicant_email")
    @classmethod
    def validate_optional_email_shape(cls, value: str | None) -> str | None:
        if value is not None and ("@" not in value or "." not in value.rsplit("@", 1)[-1]):
            raise ValueError("Укажите корректный адрес электронной почты")
        return value


class CreditApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: str
    status: str
    applicant_name: str
    applicant_email: str
    requested_amount: Decimal
    term_months: int
    monthly_income: Decimal
    monthly_obligations: Decimal
    purpose: str
    employment_type: str
    credit_score: int | None
    expert_result: str
    security_result: str
    approved_amount: Decimal | None
    created_at: datetime
    updated_at: datetime


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    credit_application_id: UUID
    action: str
    from_status: str | None
    to_status: str
    actor_role: str
    actor: str
    comment: str | None
    details: dict | None
    occurred_at: datetime


class CreditApplicationListOut(BaseModel):
    items: list[CreditApplicationOut]
    total: int


class ActionsOut(BaseModel):
    status: str
    role: str
    actions: list[str]


class HealthOut(BaseModel):
    status: str
    db: str
