from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.errors import DomainError
from app.models import CreditApplication, CreditApplicationHistory
from app.schemas import ActionRequest, CreditApplicationCreate
from app.states import get_state


VALID_ROLES = {"client", "credit_expert", "security", "back_office", "system"}


def create_application(db: Session, data: CreditApplicationCreate, actor_role: str, actor: str) -> CreditApplication:
    if actor_role != "client":
        raise DomainError(403, "ROLE_FORBIDDEN", "Создать кредитную заявку может только роль client")
    application = CreditApplication(
        number=f"CR-{datetime.now(timezone.utc):%Y%m%d}-{uuid4().hex[:8].upper()}",
        status="draft",
        **data.model_dump(),
    )
    try:
        db.add(application)
        db.flush()
        db.add(CreditApplicationHistory(
            credit_application_id=application.id,
            action="create",
            from_status=None,
            to_status="draft",
            actor_role=actor_role,
            actor=actor,
            comment="Создана новая кредитная заявка",
            details={},
        ))
        db.commit()
        db.refresh(application)
        return application
    except Exception:
        db.rollback()
        raise


def get_application(db: Session, application_id: UUID) -> CreditApplication:
    application = db.get(CreditApplication, application_id)
    if application is None:
        raise DomainError(404, "NOT_FOUND", "Кредитная заявка не найдена")
    return application


def execute_action(
    db: Session, application_id: UUID, action: str, payload: ActionRequest, actor_role: str, actor: str
) -> CreditApplication:
    application = get_application(db, application_id)
    from_status = application.status
    try:
        get_state(from_status).execute(action, actor_role, application, payload)
        application.updated_at = datetime.now(timezone.utc)
        db.add(CreditApplicationHistory(
            credit_application_id=application.id,
            action=action,
            from_status=from_status,
            to_status=application.status,
            actor_role=actor_role,
            actor=actor,
            comment=payload.comment,
            details=payload.model_dump(mode="json", exclude_none=True),
        ))
        db.commit()
        db.refresh(application)
        return application
    except Exception:
        db.rollback()
        raise


def list_applications(
    db: Session,
    statuses: list[str] | None,
    created_from: datetime | None,
    created_to: datetime | None,
    requested_amount_min,
    requested_amount_max,
    limit: int,
    offset: int,
):
    query: Select = select(CreditApplication)
    count_query = select(func.count()).select_from(CreditApplication)
    conditions = []
    if statuses:
        conditions.append(CreditApplication.status.in_(statuses))
    if created_from:
        conditions.append(CreditApplication.created_at >= created_from)
    if created_to:
        conditions.append(CreditApplication.created_at <= created_to)
    if requested_amount_min is not None:
        conditions.append(CreditApplication.requested_amount >= requested_amount_min)
    if requested_amount_max is not None:
        conditions.append(CreditApplication.requested_amount <= requested_amount_max)
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)
    total = db.scalar(count_query) or 0
    items = list(db.scalars(query.order_by(CreditApplication.created_at.desc()).limit(limit).offset(offset)))
    return items, total


def get_history(db: Session, application_id: UUID) -> list[CreditApplicationHistory]:
    get_application(db, application_id)
    return list(db.scalars(
        select(CreditApplicationHistory)
        .where(CreditApplicationHistory.credit_application_id == application_id)
        .order_by(CreditApplicationHistory.occurred_at.asc(), CreditApplicationHistory.id.asc())
    ))
