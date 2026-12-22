CLIENT = {"X-Role": "client", "X-Actor": "Ivan Ivanov"}
SYSTEM = {"X-Role": "system", "X-Actor": "System process"}
EXPERT = {"X-Role": "credit_expert", "X-Actor": "Expert Petrov"}
SECURITY = {"X-Role": "security", "X-Actor": "Security Officer"}
BACK_OFFICE = {"X-Role": "back_office", "X-Actor": "Back Office Specialist"}

PAYLOAD = {
    "applicant_name": "Иван Иванов",
    "applicant_email": "ivan@example.com",
    "requested_amount": "300000.00",
    "term_months": 24,
    "monthly_income": "150000.00",
    "monthly_obligations": "10000.00",
    "purpose": "Покупка бытовой техники",
    "employment_type": "Трудовой договор",
}


def create_and_start_review(client):
    created = client.post("/api/v1/credit-applications", json=PAYLOAD, headers=CLIENT)
    assert created.status_code == 201, created.text
    application = created.json()
    submitted = client.post(
        f"/api/v1/credit-applications/{application['id']}/actions/submit",
        json={"comment": "Заявка отправлена клиентом"}, headers=CLIENT,
    )
    assert submitted.status_code == 200, submitted.text
    started = client.post(
        f"/api/v1/credit-applications/{application['id']}/actions/start_review",
        json={}, headers=SYSTEM,
    )
    assert started.status_code == 200, started.text
    return application["id"]


def test_create_application_and_initial_history(client):
    response = client.post("/api/v1/credit-applications", json=PAYLOAD, headers=CLIENT)
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "draft"
    assert data["number"].startswith("CR-")
    history = client.get(f"/api/v1/credit-applications/{data['id']}/history")
    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["from_status"] is None
    assert history.json()[0]["action"] == "create"


def test_submit_and_system_start_review(client):
    application_id = create_and_start_review(client)
    response = client.get(f"/api/v1/credit-applications/{application_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "expert_review"


def test_parallel_expert_and_security_branches(client):
    application_id = create_and_start_review(client)
    expert = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/expert_approve",
        json={"credit_score": 720, "comment": "Платёжеспособность подтверждена"}, headers=EXPERT,
    )
    assert expert.status_code == 200
    assert expert.json()["status"] == "expert_review"
    security = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/security_pass",
        json={"comment": "Проверка безопасности завершена"}, headers=SECURITY,
    )
    assert security.status_code == 200
    assert security.json()["status"] == "back_office_review"


def test_role_cannot_execute_another_roles_action(client):
    application_id = create_and_start_review(client)
    response = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/expert_approve",
        json={"credit_score": 720}, headers=CLIENT,
    )
    assert response.status_code == 403
    assert response.json()["error"] == "ROLE_FORBIDDEN"


def test_action_not_allowed_in_current_state(client):
    created = client.post("/api/v1/credit-applications", json=PAYLOAD, headers=CLIENT)
    application_id = created.json()["id"]
    response = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/issue",
        json={}, headers=BACK_OFFICE,
    )
    assert response.status_code == 409
    assert response.json()["error"] == "ACTION_NOT_ALLOWED"


def test_credit_score_condition_is_enforced(client):
    application_id = create_and_start_review(client)
    response = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/expert_approve",
        json={"credit_score": 550}, headers=EXPERT,
    )
    assert response.status_code == 422
    assert response.json()["error"] == "CONDITION_NOT_MET"


def test_back_office_approval_and_issue(client):
    application_id = create_and_start_review(client)
    client.post(
        f"/api/v1/credit-applications/{application_id}/actions/expert_approve",
        json={"credit_score": 720}, headers=EXPERT,
    )
    client.post(
        f"/api/v1/credit-applications/{application_id}/actions/security_pass",
        json={}, headers=SECURITY,
    )
    approved = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/approve",
        json={"approved_amount": "280000.00", "comment": "Одобрено бэк-офисом"}, headers=BACK_OFFICE,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    issued = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/issue",
        json={"comment": "Кредит выдан"}, headers=BACK_OFFICE,
    )
    assert issued.status_code == 200
    assert issued.json()["status"] == "issued"


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def test_available_actions_do_not_evaluate_transition_conditions(client):
    application_id = create_and_start_review(client)
    response = client.get(
        f"/api/v1/credit-applications/{application_id}/actions",
        headers={"X-Role": "credit_expert"},
    )
    assert response.status_code == 200
    assert "expert_approve" in response.json()["actions"]


def test_revision_can_be_resubmitted(client):
    application_id = create_and_start_review(client)
    expert_request = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/request_revision",
        json={"comment": "Уточните сведения о занятости"}, headers=EXPERT,
    )
    assert expert_request.status_code == 200
    assert expert_request.json()["status"] == "expert_review"
    revision = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/security_pass",
        json={"comment": "Проверка безопасности завершена"}, headers=SECURITY,
    )
    assert revision.status_code == 200
    assert revision.json()["status"] == "revision"
    resubmitted = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/resubmit",
        json={"comment": "Сведения уточнены", "purpose": "Покупка компьютера"}, headers=CLIENT,
    )
    assert resubmitted.status_code == 200
    assert resubmitted.json()["status"] == "submitted"
    assert resubmitted.json()["purpose"] == "Покупка компьютера"


def test_system_expires_revision_after_timer(client):
    application_id = create_and_start_review(client)
    client.post(
        f"/api/v1/credit-applications/{application_id}/actions/request_revision",
        json={"comment": "Нужны дополнительные сведения"}, headers=EXPERT,
    )
    client.post(
        f"/api/v1/credit-applications/{application_id}/actions/security_pass",
        json={}, headers=SECURITY,
    )
    response = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/expire_revision",
        json={"comment": "Истёк срок ожидания ответа"}, headers=SYSTEM,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_parallel_rejection_becomes_terminal_after_both_branches(client):
    application_id = create_and_start_review(client)
    security_result = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/security_reject",
        json={"comment": "Не удалось подтвердить сведения"}, headers=SECURITY,
    )
    assert security_result.status_code == 200
    assert security_result.json()["status"] == "expert_review"
    expert_result = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/expert_approve",
        json={"credit_score": 720, "comment": "Экспертная проверка завершена"}, headers=EXPERT,
    )
    assert expert_result.status_code == 200
    assert expert_result.json()["status"] == "rejected"
    actions = client.get(
        f"/api/v1/credit-applications/{application_id}/actions",
        headers={"X-Role": "security"},
    )
    assert actions.status_code == 200
    assert actions.json()["actions"] == []


def test_client_can_cancel_draft(client):
    created = client.post("/api/v1/credit-applications", json=PAYLOAD, headers=CLIENT)
    application_id = created.json()["id"]
    response = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/cancel",
        json={"comment": "Клиент передумал"}, headers=CLIENT,
    )
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_list_filter_and_pagination(client):
    first = dict(PAYLOAD)
    second = dict(PAYLOAD, requested_amount="450000.00")
    client.post("/api/v1/credit-applications", json=first, headers=CLIENT)
    client.post("/api/v1/credit-applications", json=second, headers=CLIENT)
    response = client.get("/api/v1/credit-applications?requested_amount_min=400000&limit=1&offset=0")
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert len(response.json()["items"]) == 1
    assert response.json()["items"][0]["requested_amount"] == "450000.00"


def test_unknown_route_uses_standard_error_format(client):
    response = client.get("/not-a-route")
    assert response.status_code == 404
    assert response.json()["error"] == "NOT_FOUND"


def test_resubmit_requires_at_least_one_corrected_field(client):
    application_id = create_and_start_review(client)
    client.post(
        f"/api/v1/credit-applications/{application_id}/actions/request_revision",
        json={"comment": "Уточните цель кредита"}, headers=EXPERT,
    )
    client.post(
        f"/api/v1/credit-applications/{application_id}/actions/security_pass",
        json={}, headers=SECURITY,
    )
    response = client.post(
        f"/api/v1/credit-applications/{application_id}/actions/resubmit",
        json={"comment": "Повторная отправка без изменений"}, headers=CLIENT,
    )
    assert response.status_code == 422
    assert response.json()["error"] == "CONDITION_NOT_MET"
