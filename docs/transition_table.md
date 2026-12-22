# Таблица переходов кредитной заявки

| Текущее состояние | Действие | Роль | Условие | Новое состояние |
|---|---|---|---|---|
| draft | submit | client | Данные заявки валидны | submitted |
| draft | cancel | client | Клиент отозвал черновик | cancelled |
| submitted | start_review | system | Заявка принята в обработку | expert_review |
| submitted | cancel | client | Клиент отозвал заявку | cancelled |
| expert_review | expert_approve | credit_expert | credit_score ≥ 600 и расчётная нагрузка ≤ 0,50; ждёт вторую ветвь; обе положительные → back_office_review, если СБ отказала → rejected | expert_review / back_office_review / rejected |
| expert_review | expert_reject | credit_expert | Указан комментарий; итоговый статус ждёт результата СБ | expert_review / rejected после завершения обеих ветвей |
| expert_review | request_revision | credit_expert | Указан комментарий; ждёт завершения СБ | expert_review / revision, если СБ passed / rejected, если СБ rejected |
| expert_review | security_pass | security | Проверка СБ завершена положительно; ждёт эксперта; обе положительные → back_office_review, если эксперт отказал → rejected | expert_review / back_office_review / rejected |
| expert_review | security_reject | security | Указан комментарий; итоговый статус ждёт результата эксперта | expert_review / rejected после завершения обеих ветвей |
| revision | resubmit | client | Клиент повторно отправил уточнённые сведения | submitted |
| revision | cancel | client | Клиент отозвал заявку | cancelled |
| revision | expire_revision | system | Нет ответа на запрос доработки в течение 5 календарных дней | cancelled |
| back_office_review | approve | back_office | Одобренная сумма > 0 и ≤ запрошенной; долговая нагрузка ≤ 0,50 | approved |
| back_office_review | reject | back_office | Указан итоговый отрицательный результат | rejected |
| approved | issue | back_office | Одобрение подтверждено и выдача зафиксирована | issued |


`issued`, `rejected` и `cancelled` — конечные состояния. Переходов из них нет. Действия параллельных ветвей записываются в журнал, в том числе когда итоговый статус до завершения обеих ветвей не меняется.
