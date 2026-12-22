from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from app.errors import DomainError
from app.models import CreditApplication
from app.schemas import ActionRequest

MAX_DEBT_BURDEN = Decimal("0.50")
MIN_CREDIT_SCORE = 600


@dataclass(frozen=True)
class ActionRule:
    roles: tuple[str, ...]
    handler: Callable[[CreditApplication, ActionRequest], None]


def _set_status(status: str):
    def handler(application: CreditApplication, payload: ActionRequest) -> None:
        application.status = status
    return handler


def _require_comment(payload: ActionRequest, action: str) -> None:
    if not payload.comment or not payload.comment.strip():
        raise DomainError(422, "CONDITION_NOT_MET", f"Для действия {action} необходимо указать comment")


def _dti(application: CreditApplication) -> Decimal:
    planned_payment = application.requested_amount / Decimal(application.term_months)
    return (application.monthly_obligations + planned_payment) / application.monthly_income


def _submit(application: CreditApplication, payload: ActionRequest) -> None:
    application.status = "submitted"


def _start_review(application: CreditApplication, payload: ActionRequest) -> None:
    application.expert_result = "pending"
    application.security_result = "pending"
    application.status = "expert_review"


def _expert_approve(application: CreditApplication, payload: ActionRequest) -> None:
    if payload.credit_score is None:
        raise DomainError(422, "CONDITION_NOT_MET", "Для экспертного одобрения укажите credit_score")
    if payload.credit_score < MIN_CREDIT_SCORE:
        raise DomainError(422, "CONDITION_NOT_MET", f"Кредитный рейтинг должен быть не ниже {MIN_CREDIT_SCORE}")
    if _dti(application) > MAX_DEBT_BURDEN:
        raise DomainError(422, "CONDITION_NOT_MET", "Расчётная долговая нагрузка превышает 50% дохода")
    if application.expert_result != "pending":
        raise DomainError(409, "ACTION_ALREADY_PROCESSED", "Результат экспертной проверки уже зафиксирован")
    application.credit_score = payload.credit_score
    application.expert_result = "approved"
    _complete_parallel_checks(application)


def _expert_reject(application: CreditApplication, payload: ActionRequest) -> None:
    _require_comment(payload, "expert_reject")
    if application.expert_result != "pending":
        raise DomainError(409, "ACTION_ALREADY_PROCESSED", "Результат экспертной проверки уже зафиксирован")
    application.expert_result = "rejected"
    _complete_parallel_checks(application)


def _request_revision(application: CreditApplication, payload: ActionRequest) -> None:
    _require_comment(payload, "request_revision")
    if application.expert_result != "pending":
        raise DomainError(409, "ACTION_ALREADY_PROCESSED", "Экспертная проверка уже завершена")
    application.expert_result = "revision_requested"
    _complete_parallel_checks(application)


def _security_pass(application: CreditApplication, payload: ActionRequest) -> None:
    if application.security_result != "pending":
        raise DomainError(409, "ACTION_ALREADY_PROCESSED", "Результат проверки службы безопасности уже зафиксирован")
    application.security_result = "passed"
    _complete_parallel_checks(application)


def _security_reject(application: CreditApplication, payload: ActionRequest) -> None:
    _require_comment(payload, "security_reject")
    if application.security_result != "pending":
        raise DomainError(409, "ACTION_ALREADY_PROCESSED", "Результат проверки службы безопасности уже зафиксирован")
    application.security_result = "rejected"
    _complete_parallel_checks(application)


def _complete_parallel_checks(application: CreditApplication) -> None:
    # The overall state changes only after both parallel branches have produced a result.
    if application.expert_result == "pending" or application.security_result == "pending":
        return
    if application.expert_result == "rejected" or application.security_result == "rejected":
        application.status = "rejected"
    elif application.expert_result == "revision_requested":
        application.status = "revision"
    elif application.expert_result == "approved" and application.security_result == "passed":
        application.status = "back_office_review"
    else:
        raise DomainError(500, "INVALID_PARALLEL_RESULT", "Не удалось определить итог параллельных проверок")


def _resubmit(application: CreditApplication, payload: ActionRequest) -> None:
    editable_fields = (
        "applicant_name", "applicant_email", "requested_amount", "term_months",
        "monthly_income", "monthly_obligations", "purpose", "employment_type",
    )
    changes = {field: getattr(payload, field) for field in editable_fields if getattr(payload, field) is not None}
    if not changes:
        raise DomainError(422, "CONDITION_NOT_MET", "Для повторной отправки укажите хотя бы одно исправленное поле")
    for field, value in changes.items():
        setattr(application, field, value)
    application.expert_result = "pending"
    application.security_result = "pending"
    application.credit_score = None
    application.status = "submitted"


def _back_office_approve(application: CreditApplication, payload: ActionRequest) -> None:
    if payload.approved_amount is None:
        raise DomainError(422, "CONDITION_NOT_MET", "Укажите approved_amount")
    if payload.approved_amount > application.requested_amount:
        raise DomainError(422, "CONDITION_NOT_MET", "Одобренная сумма не может превышать сумму заявки")
    if _dti(application) > MAX_DEBT_BURDEN:
        raise DomainError(422, "CONDITION_NOT_MET", "Долговая нагрузка превышает допустимые 50%")
    application.approved_amount = payload.approved_amount
    application.status = "approved"


class State:
    code = ""
    actions: dict[str, ActionRule] = {}

    def available_actions(self, role: str) -> list[str]:
        return sorted(action for action, rule in self.actions.items() if role in rule.roles)

    def execute(
        self, action: str, role: str, application: CreditApplication, payload: ActionRequest
    ) -> None:
        rule = self.actions.get(action)
        if rule is None:
            raise DomainError(409, "ACTION_NOT_ALLOWED", f"Действие {action} недопустимо в состоянии {self.code}")
        if role not in rule.roles:
            raise DomainError(403, "ROLE_FORBIDDEN", f"Роль {role} не имеет права выполнять действие {action}")
        rule.handler(application, payload)


class DraftState(State):
    code = "draft"
    actions = {
        "submit": ActionRule(("client",), _submit),
        "cancel": ActionRule(("client",), _set_status("cancelled")),
    }


class SubmittedState(State):
    code = "submitted"
    actions = {
        "start_review": ActionRule(("system",), _start_review),
        "cancel": ActionRule(("client",), _set_status("cancelled")),
    }


class ExpertReviewState(State):
    code = "expert_review"
    actions = {
        "expert_approve": ActionRule(("credit_expert",), _expert_approve),
        "expert_reject": ActionRule(("credit_expert",), _expert_reject),
        "request_revision": ActionRule(("credit_expert",), _request_revision),
        "security_pass": ActionRule(("security",), _security_pass),
        "security_reject": ActionRule(("security",), _security_reject),
    }


class RevisionState(State):
    code = "revision"
    actions = {
        "resubmit": ActionRule(("client",), _resubmit),
        "cancel": ActionRule(("client",), _set_status("cancelled")),
        "expire_revision": ActionRule(("system",), _set_status("cancelled")),
    }


class BackOfficeReviewState(State):
    code = "back_office_review"
    actions = {
        "approve": ActionRule(("back_office",), _back_office_approve),
        "reject": ActionRule(("back_office",), _set_status("rejected")),
    }


class ApprovedState(State):
    code = "approved"
    actions = {
        "issue": ActionRule(("back_office",), _set_status("issued")),
    }


class RejectedState(State):
    code = "rejected"
    actions = {}


class IssuedState(State):
    code = "issued"
    actions = {}


class CancelledState(State):
    code = "cancelled"
    actions = {}


STATE_REGISTRY: dict[str, type[State]] = {
    state.code: state
    for state in (
        DraftState, SubmittedState, ExpertReviewState, RevisionState,
        BackOfficeReviewState, ApprovedState, RejectedState, IssuedState, CancelledState,
    )
}


def get_state(status: str) -> State:
    state_class = STATE_REGISTRY.get(status)
    if state_class is None:
        raise DomainError(500, "UNKNOWN_STATE", f"Неизвестное состояние сущности: {status}")
    return state_class()
