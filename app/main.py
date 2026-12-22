from datetime import datetime
from decimal import Decimal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, Query
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.errors import DomainError, domain_error_handler, http_error_handler, validation_error_handler
from app.schemas import (
    ActionsOut, ActionRequest, CreditApplicationCreate, CreditApplicationListOut,
    CreditApplicationOut, HealthOut, HistoryOut,
)
from app.services import (
    VALID_ROLES, create_application, execute_action, get_application, get_history,
    list_applications,
)
from app.states import get_state

app = FastAPI(title=settings.app_title, version=settings.app_version)
app.add_exception_handler(DomainError, domain_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_exception_handler(StarletteHTTPException, http_error_handler)


@app.get("/health", response_model=HealthOut, tags=["system"])
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "db": "ok"}
    except SQLAlchemyError as exc:
        db.rollback()
        raise DomainError(503, "DATABASE_UNAVAILABLE", "База данных недоступна") from exc


def actor_headers(
    x_role: str = Header(..., alias="X-Role", min_length=2, max_length=32),
    x_actor: str = Header(..., alias="X-Actor", min_length=2, max_length=200),
):
    if x_role not in VALID_ROLES:
        raise DomainError(403, "ROLE_FORBIDDEN", f"Неизвестная роль: {x_role}")
    return x_role, x_actor


@app.post(
    "/api/v1/credit-applications",
    response_model=CreditApplicationOut,
    status_code=201,
    tags=["credit-applications"],
)
def create_credit_application(
    payload: CreditApplicationCreate,
    db: Session = Depends(get_db),
    actor: tuple[str, str] = Depends(actor_headers),
):
    role, name = actor
    return create_application(db, payload, role, name)


@app.get("/api/v1/credit-applications", response_model=CreditApplicationListOut, tags=["credit-applications"])
def get_credit_applications(
    status: list[str] | None = Query(default=None),
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    requested_amount_min: Decimal | None = Query(default=None, ge=0),
    requested_amount_max: Decimal | None = Query(default=None, gt=0),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    items, total = list_applications(
        db, status, created_from, created_to, requested_amount_min, requested_amount_max, limit, offset
    )
    return {"items": items, "total": total}


@app.get("/api/v1/credit-applications/{application_id}", response_model=CreditApplicationOut, tags=["credit-applications"])
def get_credit_application(application_id: UUID, db: Session = Depends(get_db)):
    return get_application(db, application_id)


@app.get("/api/v1/credit-applications/{application_id}/actions", response_model=ActionsOut, tags=["workflow"])
def get_available_actions(
    application_id: UUID,
    x_role: str = Header(..., alias="X-Role"),
    db: Session = Depends(get_db),
):
    if x_role not in VALID_ROLES:
        raise DomainError(403, "ROLE_FORBIDDEN", f"Неизвестная роль: {x_role}")
    application = get_application(db, application_id)
    actions = get_state(application.status).available_actions(x_role)
    return {"status": application.status, "role": x_role, "actions": actions}


@app.post(
    "/api/v1/credit-applications/{application_id}/actions/{action}",
    response_model=CreditApplicationOut,
    tags=["workflow"],
)
def post_action(
    application_id: UUID,
    action: str,
    payload: ActionRequest,
    db: Session = Depends(get_db),
    actor: tuple[str, str] = Depends(actor_headers),
):
    role, name = actor
    return execute_action(db, application_id, action, payload, role, name)


@app.get("/api/v1/credit-applications/{application_id}/history", response_model=list[HistoryOut], tags=["history"])
def get_credit_application_history(application_id: UUID, db: Session = Depends(get_db)):
    return get_history(db, application_id)
