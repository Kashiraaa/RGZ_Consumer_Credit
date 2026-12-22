# RGZ Consumer Credit — вариант 13

Учебное REST-приложение для моделирования процесса потребительского кредитования. Ключевая сущность — **кредитная заявка**. Участники процесса: клиент, кредитный эксперт, служба безопасности и бэк-офис.

> Учебная модель процесса. В рамках задания не реализуются аутентификация, интеграции с внешними бюро/банками и отраслевые юридические проверки. Заголовки `X-Role` и `X-Actor` используются только для моделирования исполнителя и роли.

## 1. Стек

- Python 3.12, FastAPI, Pydantic 2;
- SQLAlchemy 2.x, PostgreSQL 16;
- Docker, Docker Compose;
- pytest, Ruff;
- GitHub Actions.

## 2. Структура репозитория

```text
.
├── .github/workflows/pipeline.yml
├── app/
│   ├── config.py
│   ├── database.py
│   ├── errors.py
│   ├── main.py
│   ├── models.py
│   ├── schemas.py
│   ├── services.py
│   └── states.py
├── docs/
│   ├── bpmn_credit_application.bpmn
│   ├── bpmn_credit_application.dot
│   ├── bpmn_credit_application.png
│   ├── state_machine.puml
│   ├── state_machine.dot
│   ├── state_machine.png
│   ├── transition_table.csv
│   ├── transition_table.md
│   └── domain_model.md
├── scripts/create_schema.py
├── tests/
├── .env.example
├── .gitignore
├── Dockerfile
├── compose.yaml
├── pyproject.toml
├── requirements.txt
└── README.md
```

## 3. Модель состояний

Коды состояний сущности:

| Код | Название | Описание |
|---|---|---|
| `draft` | Черновик | Клиент заполняет и сохраняет кредитную заявку до отправки. |
| `submitted` | Отправлена | Заявка отправлена клиентом и ожидает запуска проверок системой. |
| `expert_review` | Параллельная проверка | Кредитный эксперт и служба безопасности независимо выполняют свои проверки. |
| `revision` | На доработке | Эксперт запросил у клиента уточнение или исправление сведений. |
| `back_office_review` | Проверка бэк-офисом | Обе параллельные проверки успешны, заявка передана на итоговое решение. |
| `approved` | Одобрена | Бэк-офис утвердил сумму кредита, но выдача ещё не зафиксирована. |
| `rejected` | Отказ | По заявке принято отрицательное решение. |
| `issued` | Выдана | Выдача кредита зафиксирована в учебной модели. |
| `cancelled` | Закрыта | Заявка отменена клиентом или закрыта системой по истечении срока. |

Терминальные состояния: `rejected`, `issued`, `cancelled`. Из них переходы не предусмотрены.

### Параллельные проверки

После `start_review` заявка переходит в `expert_review`. В сущности хранятся независимые поля:

- `expert_result`: `pending`, `approved`, `rejected`, `revision_requested`;
- `security_result`: `pending`, `passed`, `rejected`.

Действия кредитного эксперта и службы безопасности не перезаписывают результат другой ветви. После получения обоих результатов заявка переходит в `back_office_review`, если эксперт одобрил заявку и СБ прошла проверку; в `revision`, если эксперт запросил доработку и СБ не выявила отказа; в `rejected`, если хотя бы одна ветвь завершилась отказом. Пока одна из ветвей имеет `pending`, общий статус остаётся `expert_review`.

### Бизнес-условия

- Экспертное одобрение требует `credit_score >= 600`.
- Расчётная долговая нагрузка `(monthly_obligations + requested_amount / term_months) / monthly_income` не должна превышать 0,50.
- Бэк-офис указывает `approved_amount`; сумма должна быть положительной и не превышать `requested_amount`.
- Действия `expert_reject`, `request_revision`, `security_reject` требуют непустой комментарий.
- `expire_revision` моделирует таймерный переход ролью `system`, если клиент не ответил на запрос доработки в течение 5 календарных дней; реальный планировщик в рамках задания не создаётся.

## 4. Роли

| Роль | Код `X-Role` | Основные действия |
|---|---|---|
| Клиент | `client` | Создание, отправка, повторная отправка, отмена заявки |
| Кредитный эксперт | `credit_expert` | Одобрение/отклонение экспертной ветви, запрос доработки |
| Служба безопасности | `security` | Положительный или отрицательный результат проверки безопасности |
| Бэк-офис | `back_office` | Итоговое одобрение/отказ, фиксация выдачи |
| Система | `system` | Запуск проверок, закрытие одобрения по таймеру |

Аутентификация не реализована. Заголовки `X-Role` и `X-Actor` — учебный механизм указания роли и имени исполнителя.

## 5. Локальный запуск через Docker Desktop (Windows / PowerShell)

Установите и запустите Docker Desktop. Откройте PowerShell в корне проекта.

```powershell
Copy-Item .env.example .env
notepad .env
```

В `.env` задайте собственный пароль `POSTGRES_PASSWORD` и такой же пароль в строке `DATABASE_URL` не требуется менять для Compose (Compose формирует URL из отдельных переменных). Для простого запуска используйте пароль из латинских букв и цифр, без `@`, `:` и `/`.

Запуск:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs migrate
docker compose logs app
```

Ожидаемое состояние: сервис `db` — healthy, `migrate` — exited с кодом 0, `app` — запущен. PostgreSQL доступен только внутри сети Compose и не публикуется на хост.

Открыть Swagger UI: <http://localhost:8000/docs>

Проверка работоспособности:

```powershell
Invoke-RestMethod http://localhost:8000/health
```

Ожидаемый ответ:

```json
{"status":"ok","db":"ok"}
```

Остановка:

```powershell
docker compose down
```

Удаление также тома БД (все учебные данные будут удалены):

```powershell
docker compose down -v
```

## 6. Установка зависимостей и локальный запуск без Docker

Рекомендуется Python 3.12.

```powershell
py -3.12 -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

По умолчанию для локального запуска используется SQLite, чтобы можно было проверить API без установленного PostgreSQL. Для сдаваемого интеграционного сценария основной СУБД остаётся PostgreSQL 16, поднимаемый через Docker Compose.

```powershell
python -m scripts.create_schema
uvicorn app.main:app --reload
```

Локальный API: <http://127.0.0.1:8000/docs>

## 7. REST API

Базовый путь сущности: `/api/v1/credit-applications`.

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/api/v1/credit-applications` | Создать заявку в `draft`, записать событие `create` |
| GET | `/api/v1/credit-applications/{id}` | Получить заявку |
| GET | `/api/v1/credit-applications` | Список с фильтрами и пагинацией |
| GET | `/api/v1/credit-applications/{id}/actions` | Получить действия, доступные роли из `X-Role` |
| POST | `/api/v1/credit-applications/{id}/actions/{action}` | Выполнить действие |
| GET | `/api/v1/credit-applications/{id}/history` | Получить историю в порядке выполнения |
| GET | `/health` | Выполнить `SELECT 1` и проверить БД |

Список поддерживает повторяющийся параметр `status`, `created_from`, `created_to`, `requested_amount_min`, `requested_amount_max`, `limit` (1–100) и `offset`. Сортировка выполняется по `created_at` по убыванию; ответ содержит `items` и `total`.

### Пример полного сценария через PowerShell

Создать заявку:

```powershell
$headersClient = @{ "X-Role" = "client"; "X-Actor" = "Ivan Ivanov" }
$body = @{
  applicant_name = "Иван Иванов"
  applicant_email = "ivan@example.com"
  requested_amount = "300000.00"
  term_months = 24
  monthly_income = "150000.00"
  monthly_obligations = "10000.00"
  purpose = "Покупка бытовой техники"
  employment_type = "Трудовой договор"
} | ConvertTo-Json
$app = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications" -Headers $headersClient -ContentType "application/json" -Body $body
$appId = $app.id
$app
```

Отправить заявку и запустить проверку системой:

```powershell
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/submit" -Headers $headersClient -ContentType "application/json" -Body '{"comment":"Заявка отправлена"}'
$headersSystem = @{ "X-Role" = "system"; "X-Actor" = "System" }
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/start_review" -Headers $headersSystem -ContentType "application/json" -Body '{}'
```

Выполнить параллельные проверки (команды можно выполнять в любом порядке):

```powershell
$headersExpert = @{ "X-Role" = "credit_expert"; "X-Actor" = "Credit Expert" }
$headersSecurity = @{ "X-Role" = "security"; "X-Actor" = "Security Officer" }
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/expert_approve" -Headers $headersExpert -ContentType "application/json" -Body '{"credit_score":720,"comment":"Проверка эксперта пройдена"}'
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/security_pass" -Headers $headersSecurity -ContentType "application/json" -Body '{"comment":"Проверка безопасности пройдена"}'
```

После успешного завершения обеих ветвей статус станет `back_office_review`. Затем:

```powershell
$headersOffice = @{ "X-Role" = "back_office"; "X-Actor" = "Back Office" }
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/approve" -Headers $headersOffice -ContentType "application/json" -Body '{"approved_amount":"280000.00","comment":"Одобрено"}'
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/issue" -Headers $headersOffice -ContentType "application/json" -Body '{"comment":"Кредит выдан"}'
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/credit-applications/$appId/history"
```

### Дополнительный сценарий: возврат на доработку и повторная отправка

В альтернативном сценарии после `start_review` кредитный эксперт может запросить исправления. Если проверка службы безопасности ещё выполняется, статус останется `expert_review`, потому что обе параллельные ветви должны завершиться. После положительного результата СБ статус станет `revision`; при отрицательном результате — `rejected`.

```powershell
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/request_revision" -Headers $headersExpert -ContentType "application/json" -Body '{"comment":"Уточните цель кредита"}'
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/security_pass" -Headers $headersSecurity -ContentType "application/json" -Body '{"comment":"Проверка СБ пройдена"}'
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/credit-applications/$appId/actions/resubmit" -Headers $headersClient -ContentType "application/json" -Body '{"comment":"Исправил сведения","purpose":"Покупка компьютера"}'
```

При `resubmit` необходимо передать хотя бы одно исправленное поле заявки. Поля валидируются Pydantic-моделью; результаты обеих проверок сбрасываются в `pending`, а заявка возвращается в `submitted`.

## 8. Формат ошибок

Все ошибки API возвращаются в едином формате:

```json
{"error":"<код>","detail":"<описание>"}
```

| HTTP | Код | Значение |
|---:|---|---|
| 404 | `NOT_FOUND` | Заявка не найдена |
| 403 | `ROLE_FORBIDDEN` | Роль не имеет права выполнять действие |
| 409 | `ACTION_NOT_ALLOWED` | Действие недопустимо в текущем состоянии |
| 422 | `CONDITION_NOT_MET` / `VALIDATION_ERROR` | Не выполнено бизнес-условие или некорректные данные |
| 503 | `DATABASE_UNAVAILABLE` | База данных недоступна для `/health` |

Каждое бизнес-действие выполняется в одной транзакции: изменяются поля сущности, обновляется статус (если требуется) и добавляется запись истории. История является append-only журналом: приложение не предоставляет операций обновления или удаления, а для PostgreSQL скрипт `create_schema.py` дополнительно устанавливает триггер, запрещающий UPDATE и DELETE в таблице истории.

## 9. Тестирование

Минимальный набор включает сценарии создания и истории, запуска процесса, параллельного завершения проверок, ролевого запрета, проверки бизнес-условий, итогового одобрения и выдачи, а также `/health`. Запуск:

```powershell
pytest -v
ruff check app scripts tests
```

Для ручной локальной проверки тесты по умолчанию используют SQLite in-memory. В CI переменная `TEST_DATABASE_URL` направляется на PostgreSQL 16 service container; до запуска тестов выполняется `python -m scripts.create_schema`.

## 10. CI/CD и Secrets

Workflow находится в `.github/workflows/pipeline.yml` и запускается на `pull_request` в `main` и `push` в `main`.

Проверки `lint`, `test` и `build` независимы и могут выполняться параллельно. Стадия `deploy` запускается только после успешных проверок и только после push в `main`. Она поднимает временный Compose-стенд на runner, проверяет `/health`, создаёт кредитную заявку и отправляет её действие `submit`, затем удаляет контейнеры и временный том.

Перед первым прогоном CI добавьте в GitHub: **Settings → Secrets and variables → Actions → New repository secret** с именем `POSTGRES_PASSWORD`. Значение должно быть непустым. Используйте длинный пароль из букв и цифр, чтобы избежать необходимости URL-кодирования символов в строке подключения.

После первого запуска workflow откройте Settings → Rules → Rulesets и настройте защиту `main`: требовать Pull Request, обязательные checks `lint`, `test`, `build`, запретить force push и удаление ветки; Bypass list оставить пустым. Для реального учебного репозитория проверьте, что правило применяется к `main`.

### Замер времени CI (не заполнять вымышленными значениями)

Методичка требует не менее трёх прогонов каждого варианта. Пошаговая процедура:

1. Для базового варианта создайте временную ветку `benchmark/sequential` от актуального `main`.
2. Скопируйте содержимое `docs/pipeline_sequential_reference.yml` в `.github/workflows/pipeline.yml` этой временной ветки. В эталонном варианте job `test` зависит от `lint`, а `build` зависит от `test`; кэширование pip не используется. Pull Request из этой ветки не сливайте.
3. После запуска workflow откройте Actions → соответствующий запуск и запишите `Total duration`. Нажмите `Re-run all jobs` ещё два раза и получите три значения.
4. Закройте временный Pull Request без слияния и удалите временную ветку.
5. Убедитесь, что актуальный `pipeline.yml` из `main` запускает `lint`, `test`, `build` параллельно и содержит `cache: pip` в `setup-python`.
6. Дождитесь хотя бы одного успешного запуска workflow в `main`, чтобы кэш зависимостей был заполнен.
7. Создайте временную ветку `benchmark/parallel-cache` от `main`, откройте Pull Request без изменений приложения и трижды запустите workflow через `Re-run all jobs`. Запишите `Total duration` каждого прогона. Этот PR также не сливайте, если в нём нет полезных изменений.
8. Рассчитайте среднее арифметическое каждого набора: `(t1 + t2 + t3) / 3`. В отчёте сравните средние значения и укажите процент изменения времени: `(T_before - T_after) / T_before × 100%`.

| Вариант | Прогон 1 | Прогон 2 | Прогон 3 | Среднее |
|---|---:|---:|---:|---:|
| Последовательный, без кэша | заполнить | заполнить | заполнить | рассчитать |
| Параллельный, с кэшем | заполнить | заполнить | заполнить | рассчитать |

## 11. Что приложить к отчёту по РГЗ

- BPMN-диаграмму процесса и UML-диаграмму состояний;
- фрагмент таблицы переходов;
- `docker compose ps` со здоровой БД, завершённым `migrate` и работающим `app`;
- Swagger: создание заявки, доступные действия и история;
- результаты параллельных проверок и финальной выдачи;
- демонстрацию ошибочных ответов 403, 409 и 422;
- GitHub Actions с успешными `lint`, `test`, `build`, `deploy`;
- Ruleset ветки `main` и измерения времени CI.

Подтверждения должны быть получены из фактического запуска на компьютере и в GitHub. Не вставляйте условные изображения вместо реальных результатов.

## CI/CD verification

The GitHub Actions pipeline validates code quality, runs tests with PostgreSQL 16, builds the Docker image and performs deployment smoke tests.
