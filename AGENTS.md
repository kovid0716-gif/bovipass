# AGENTS.md — правила для ИИ-агентов и новых разработчиков

Этот файл читают ИИ-ассистенты для программирования и люди, которые впервые открыли проект.
Здесь всё, что нужно, чтобы вносить изменения и ничего не сломать. Обзор продукта — в [README.md](README.md).

## Проект в двух словах

BoviPass — цифровой паспорт КРС. Сервер на Python/FastAPI переносит Excel служб молочного комплекса в БД
и отдаёт API. Интерфейс на React/TypeScript. Схема БД — [docs/DB_SCHEMA.md](docs/DB_SCHEMA.md),
архитектура — [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Команды

```bash
# сервер (из папки backend, Python 3.12)
python -m venv .venv && .venv/Scripts/activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest                                     # все тесты; должны быть зелёными
python -m app.cli import ../data/case1.xlsx          # загрузить Excel заказчика (~12 с)
python -m app.schema_doc                             # перегенерировать docs/DB_SCHEMA.md
uvicorn app.main:app --port 8000

# интерфейс (из папки frontend, Node 20+)
npm ci
npm run build        # проверка типов TypeScript + сборка; сервер раздаёт frontend/dist
npm run dev          # разработка на :5173, /api проксируется на :8000
```

Готовность изменения: `python -m pytest` и `npm run build` проходят без ошибок. CI в `.github/workflows/ci.yml` запускает то же самое.

## Где что менять

| Задача | Файл |
|---|---|
| Таблицы и поля БД | `backend/app/models.py`, затем `python -m app.schema_doc` |
| Чистка значений из Excel (даты, ИНЖ, справочники) | `backend/app/etl/normalize.py` |
| Привязка записей к животным | `backend/app/etl/matching.py` |
| Порядок загрузки листов, журнал качества | `backend/app/etl/loader.py` |
| Расчёты по стаду, полнота истории, календарь работ | `backend/app/services/analytics.py` |
| Ввод событий и их проверки | `backend/app/services/events.py` |
| Кто что видит и вносит | `backend/app/security.py` (матрицы `VIEW`, `EDIT`, `ADMIN`) |
| Генетический щит | `backend/app/services/genetics.py` |
| Экраны интерфейса | `frontend/src/pages/*.tsx` |

## Правила

1. **Ни одна строка Excel не теряется молча.** Каждая строка либо загружена, либо отклонена с записью в `data_issues` (лист, строка, причина). Тест `test_every_row_accounted_for` проверяет `read = loaded + rejected`.
2. **Животное идентифицирует ИНЖ, а не инвентарный номер.** Номера переиспользуются после выбытия, поэтому номер в событии разрешается по дате через `InvIndex.resolve(inv, date)`.
3. **Права проверяются на сервере.** Интерфейс только прячет недоступное. Новое действие — сначала в матрицу `security.py`, затем `require_edit` / `require_admin` в обработчике.
4. **Меняете модели — обновите схему.** После правки `models.py` выполните `python -m app.schema_doc`. Иначе упадёт тест `test_db_schema_doc_is_up_to_date`.
5. **Цифры в интерфейсе объяснены.** В начале каждой страницы `frontend/src/pages` есть комментарий «Откуда цифры»: API, таблицы, формула. Добавили или изменили метрику — обновите комментарий.
6. **Пороги — в константах.** Зоотехнические нормы (стельность 280 дн., запуск за 60 дн., SCC > 200 и т.д.) лежат в начале `analytics.py` и `genetics.py`. Не вписывайте числа в код в другом месте.
7. **Честные данные.** Не выдумывайте показатели точности или результаты испытаний. Всё, что показывает интерфейс, считается из данных и воспроизводится тестами.
8. **Секреты и данные заказчика не коммитятся.** `.env`, `backend/.secret_key`, `*.db`, `data/*.xlsx` — в `.gitignore`. Ключ языковой модели — только через переменную окружения `ANTHROPIC_API_KEY`.
9. **Тексты интерфейса — на русском**, простыми словами пользователя (зоотехник, ветврач, оператор), без технических терминов.
10. **Тесты — на синтетической книге.** `backend/tests/conftest.py` собирает маленький Excel со всеми видами проблем реальных данных. Новая проблема данных — сначала строка в эту книгу и тест, потом исправление.

## Окружение

- Демо-режим (`DEMO_USERS=1`): вход без пароля, роль переключается в шапке (`POST /api/auth/demo/{role}`). На пилоте `DEMO_USERS=0`, вход по паролю.
- `REFERENCE_DATE=auto` — сроки считаются от последней даты в данных (демо), `today` — от текущей даты (пилот).
- Windows со Smart App Control блокирует нативный модуль SQLAlchemy. Установка: `set DISABLE_SQLALCHEMY_CEXT=1 && pip install --no-binary sqlalchemy sqlalchemy` (`start.bat` делает это сам).
- Коммиты — на русском, в повелительном или назывном стиле, одна логическая правка на коммит.
