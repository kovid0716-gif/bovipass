# Схема базы данных BoviPass

> Сгенерировано из моделей SQLAlchemy (`backend/app/models.py`) командой `python -m app.schema_doc` в папке `backend`. Не редактируйте вручную.

## Связи

```mermaid
erDiagram
    animals |o--o{ animals : "dam_id"
    animals |o--o{ audit_log : "animal_id"
    animals |o--o{ calvings : "calf_id"
    animals |o--o{ data_issues : "animal_id"
    animals |o--o{ treatments : "animal_id"
    animals |o--o{ usage_events : "animal_id"
    animals ||--o{ calvings : "animal_id"
    animals ||--o{ disposals : "animal_id"
    animals ||--o{ inseminations : "animal_id"
    animals ||--o{ inv_assignments : "animal_id"
    animals ||--o{ milk_tests : "animal_id"
    animals ||--o{ movements : "animal_id"
    animals ||--o{ vet_procedures : "animal_id"
    bulls |o--o{ animals : "sire_id"
    bulls |o--o{ inseminations : "bull_id"
    import_runs |o--o{ data_issues : "run_id"
    import_runs |o--o{ match_reviews : "run_id"
    users |o--o{ audit_log : "user_id"
    users |o--o{ calvings : "created_by_id"
    users |o--o{ disposals : "created_by_id"
    users |o--o{ import_runs : "user_id"
    users |o--o{ inseminations : "created_by_id"
    users |o--o{ match_reviews : "resolved_by_id"
    users |o--o{ milk_tests : "created_by_id"
    users |o--o{ movements : "created_by_id"
    users |o--o{ treatments : "created_by_id"
    users |o--o{ usage_events : "user_id"
    users |o--o{ vet_procedures : "created_by_id"
    bulls {
        int id PK
        string code UK
        string name
        string breed
        string supplier
        string country
    }
    users {
        int id PK
        string login UK
        string full_name
        string role
        string password_hash
        bool is_active
        datetime created_at
    }
    animals {
        int id PK
        string inj UK
        int inv_no
        string name
        string sex
        string breed
        date birth_date
        int dam_id FK
        string dam_raw
        int sire_id FK
        string sire_raw
        string origin
        string origin_country_no
        date arrival_date
        string group
        string status
        date exit_date
        text note
        string source
        int source_row
        datetime updated_at
        datetime created_at
    }
    import_runs {
        int id PK
        datetime started_at
        datetime finished_at
        string filename
        string status
        json stats
        int user_id FK
    }
    audit_log {
        int id PK
        datetime ts
        int user_id FK
        string user_name
        string role
        string action
        string entity
        int entity_id
        int animal_id FK
        string summary
        json payload
    }
    calvings {
        int id PK
        int animal_id FK
        date date
        int lactation_no
        string ease
        string calf_sex
        float calf_weight
        int calf_inv
        int calf_id FK
        bool twins
        bool calf_died
        bool retained_placenta
        string note
        string source_sheet
        int source_row
        int created_by_id FK
        datetime created_at
    }
    data_issues {
        int id PK
        int run_id FK
        string sheet
        int row
        string severity
        string code
        string message
        int animal_id FK
        json raw
        string status
    }
    disposals {
        int id PK
        int animal_id FK
        date date
        string kind
        string kind_raw
        string reason
        float live_weight
        string act_no
        string source_sheet
        int source_row
        int created_by_id FK
        datetime created_at
    }
    inseminations {
        int id PK
        int animal_id FK
        date date
        int bull_id FK
        string bull_raw
        bool sexed_semen
        string technician
        string heat_detection
        date preg_check_date
        string preg_result
        string source_sheet
        int source_row
        int created_by_id FK
        datetime created_at
    }
    inv_assignments {
        int id PK
        int animal_id FK
        int inv_no
        date valid_from
        date valid_to
    }
    match_reviews {
        int id PK
        int run_id FK
        string sheet
        int row
        string entity
        int entity_id
        string raw_ref
        json candidates
        int suggested_animal_id
        float confidence
        string status
        int resolved_by_id FK
        datetime resolved_at
    }
    milk_tests {
        int id PK
        int animal_id FK
        date date
        float milk_kg
        float fat_pct
        float protein_pct
        float scc
        int dim
        int lactation_no
        string source_sheet
        int source_row
        int created_by_id FK
        datetime created_at
    }
    movements {
        int id PK
        int animal_id FK
        date date
        string from_group
        string to_group
        string reason
        string source_sheet
        int source_row
        int created_by_id FK
        datetime created_at
    }
    treatments {
        int id PK
        int animal_id FK
        string animal_ref_raw
        date date
        string diagnosis
        string diagnosis_raw
        string drug
        string dose
        string route
        int course_days
        int milk_withdrawal_days
        date withdrawal_until
        string vet
        string match_method
        float match_confidence
        string source_sheet
        int source_row
        int created_by_id FK
        datetime created_at
    }
    usage_events {
        int id PK
        datetime ts
        int user_id FK
        string role
        string kind
        int animal_id FK
        string engine
        string feedback
        datetime feedback_at
    }
    vet_procedures {
        int id PK
        int animal_id FK
        date date
        string kind
        string title
        bool is_test
        string drug
        string batch
        string result
        string result_raw
        string source_sheet
        int source_row
        int created_by_id FK
        datetime created_at
    }
```

## Таблицы

### `bulls` — Справочник быков-производителей

Base class used for declarative class definitions.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `code` | string | уникально, NOT NULL |  |
| `name` | string | NOT NULL |  |
| `breed` | string |  |  |
| `supplier` | string |  |  |
| `country` | string |  |  |

### `users` — Пользователи и роли

Base class used for declarative class definitions.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `login` | string | уникально, NOT NULL |  |
| `full_name` | string | NOT NULL |  |
| `role` | string | NOT NULL |  |
| `password_hash` | string | NOT NULL |  |
| `is_active` | bool | NOT NULL |  |
| `created_at` | datetime | NOT NULL |  |

### `animals` — Животное — паспорт. Идентификатор жизни — ИНЖ

Base class used for declarative class definitions.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `inj` | string | уникально | ИНЖ, номер ушной бирки, формат KZT + 9 цифр; уникален |
| `inv_no` | int |  | инвентарный номер (текущий или последний) |
| `name` | string |  |  |
| `sex` | string | NOT NULL |  |
| `breed` | string |  |  |
| `birth_date` | date |  |  |
| `dam_id` | int | FK → `animals.id` | мать (ссылка на animals) |
| `dam_raw` | string |  |  |
| `sire_id` | int | FK → `bulls.id` | отец (ссылка на bulls) |
| `sire_raw` | string |  |  |
| `origin` | string |  |  |
| `origin_country_no` | string |  |  |
| `arrival_date` | date |  |  |
| `group` | string |  |  |
| `status` | string | NOT NULL | active / sold / culled / dead / disposed / unknown |
| `exit_date` | date |  |  |
| `note` | text |  |  |
| `source` | string | NOT NULL | registry — из реестра; reconstructed — восстановлено по событиям; manual — заведено в системе |
| `source_row` | int |  | строка исходного Excel |
| `updated_at` | datetime |  |  |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_animals_group` (group); `ix_animals_inj` (inj); `ix_animals_inv_no` (inv_no); `ix_animals_name` (name); `ix_animals_status` (status)

### `import_runs` — Запуски переноса Excel со статистикой

Base class used for declarative class definitions.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `started_at` | datetime | NOT NULL |  |
| `finished_at` | datetime |  |  |
| `filename` | string | NOT NULL |  |
| `status` | string | NOT NULL | active / sold / culled / dead / disposed / unknown |
| `stats` | json |  |  |
| `user_id` | int | FK → `users.id` |  |

### `audit_log` — Журнал изменений: кто, когда, что внёс

Журнал изменений: кто, когда и что внёс.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `ts` | datetime | NOT NULL |  |
| `user_id` | int | FK → `users.id` |  |
| `user_name` | string |  |  |
| `role` | string |  |  |
| `action` | string | NOT NULL |  |
| `entity` | string | NOT NULL |  |
| `entity_id` | int |  |  |
| `animal_id` | int | FK → `animals.id` |  |
| `summary` | string | NOT NULL |  |
| `payload` | json |  |  |

Индексы: `ix_audit_animal` (animal_id, ts); `ix_audit_log_ts` (ts)

### `calvings` — Отёлы и телята

Откуда пришла запись: строка исходного Excel или ручной ввод пользователя.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id`, NOT NULL |  |
| `date` | date | NOT NULL |  |
| `lactation_no` | int |  |  |
| `ease` | string |  |  |
| `calf_sex` | string |  |  |
| `calf_weight` | float |  |  |
| `calf_inv` | int |  |  |
| `calf_id` | int | FK → `animals.id` | телёнок (ссылка на animals) |
| `twins` | bool | NOT NULL |  |
| `calf_died` | bool | NOT NULL |  |
| `retained_placenta` | bool | NOT NULL |  |
| `note` | string |  |  |
| `source_sheet` | string |  | лист исходного Excel |
| `source_row` | int |  | строка исходного Excel |
| `created_by_id` | int | FK → `users.id` | кто внёс запись в системе (ссылка на users) |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_calvings_animal_date` (animal_id, date)

### `data_issues` — Замечания к качеству исходных данных (лист и строка Excel)

Замечание к качеству исходных данных, найденное при переносе.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `run_id` | int | FK → `import_runs.id` |  |
| `sheet` | string | NOT NULL |  |
| `row` | int |  |  |
| `severity` | string | NOT NULL | error / warning / info |
| `code` | string | NOT NULL |  |
| `message` | string | NOT NULL |  |
| `animal_id` | int | FK → `animals.id` |  |
| `raw` | json |  |  |
| `status` | string | NOT NULL | active / sold / culled / dead / disposed / unknown |

Индексы: `ix_data_issues_animal_id` (animal_id); `ix_issue_code` (code)

### `disposals` — Выбытие: продажа, выбраковка, гибель

Откуда пришла запись: строка исходного Excel или ручной ввод пользователя.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id`, NOT NULL |  |
| `date` | date | NOT NULL |  |
| `kind` | string | NOT NULL |  |
| `kind_raw` | string |  |  |
| `reason` | string |  |  |
| `live_weight` | float |  |  |
| `act_no` | string |  |  |
| `source_sheet` | string |  | лист исходного Excel |
| `source_row` | int |  | строка исходного Excel |
| `created_by_id` | int | FK → `users.id` | кто внёс запись в системе (ссылка на users) |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_disposals_animal_date` (animal_id, date)

### `inseminations` — Осеменения и результаты УЗИ

Откуда пришла запись: строка исходного Excel или ручной ввод пользователя.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id`, NOT NULL |  |
| `date` | date | NOT NULL |  |
| `bull_id` | int | FK → `bulls.id` |  |
| `bull_raw` | string |  |  |
| `sexed_semen` | bool | NOT NULL |  |
| `technician` | string |  |  |
| `heat_detection` | string |  |  |
| `preg_check_date` | date |  |  |
| `preg_result` | string |  | pregnant / open |
| `source_sheet` | string |  | лист исходного Excel |
| `source_row` | int |  | строка исходного Excel |
| `created_by_id` | int | FK → `users.id` | кто внёс запись в системе (ссылка на users) |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_inseminations_animal_date` (animal_id, date)

### `inv_assignments` — История инвентарных номеров (номер переиспользуется после выбытия)

Период, в течение которого животное носило инвентарный номер.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id`, NOT NULL |  |
| `inv_no` | int | NOT NULL | инвентарный номер (текущий или последний) |
| `valid_from` | date |  | с какой даты животное носит номер |
| `valid_to` | date |  | по какую дату (выбытие или передача номера) |

Индексы: `ix_inv_assign_no` (inv_no, valid_from)

### `match_reviews` — Очередь сверки: записи ветжурнала «только кличка»

Очередь сверки: запись, животное для которой определено не однозначно.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `run_id` | int | FK → `import_runs.id` |  |
| `sheet` | string | NOT NULL |  |
| `row` | int |  |  |
| `entity` | string | NOT NULL |  |
| `entity_id` | int | NOT NULL |  |
| `raw_ref` | string | NOT NULL |  |
| `candidates` | json | NOT NULL | JSON: кандидаты, вероятности, объяснения |
| `suggested_animal_id` | int |  |  |
| `confidence` | float | NOT NULL |  |
| `status` | string | NOT NULL | auto / pending / confirmed / rejected |
| `resolved_by_id` | int | FK → `users.id` |  |
| `resolved_at` | datetime |  |  |

Индексы: `ix_match_reviews_status` (status)

### `milk_tests` — Контрольные дойки

Откуда пришла запись: строка исходного Excel или ручной ввод пользователя.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id`, NOT NULL |  |
| `date` | date | NOT NULL |  |
| `milk_kg` | float |  |  |
| `fat_pct` | float |  |  |
| `protein_pct` | float |  |  |
| `scc` | float |  | соматические клетки, тыс./мл |
| `dim` | int |  | день лактации на дату дойки |
| `lactation_no` | int |  |  |
| `source_sheet` | string |  | лист исходного Excel |
| `source_row` | int |  | строка исходного Excel |
| `created_by_id` | int | FK → `users.id` | кто внёс запись в системе (ссылка на users) |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_milk_tests_animal_date` (animal_id, date)

### `movements` — Переводы между группами

Откуда пришла запись: строка исходного Excel или ручной ввод пользователя.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id`, NOT NULL |  |
| `date` | date | NOT NULL |  |
| `from_group` | string |  |  |
| `to_group` | string |  |  |
| `reason` | string |  |  |
| `source_sheet` | string |  | лист исходного Excel |
| `source_row` | int |  | строка исходного Excel |
| `created_by_id` | int | FK → `users.id` | кто внёс запись в системе (ссылка на users) |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_movements_animal_date` (animal_id, date)

### `treatments` — Ветжурнал: лечение и сроки ожидания по молоку

Откуда пришла запись: строка исходного Excel или ручной ввод пользователя.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id` |  |
| `animal_ref_raw` | string |  |  |
| `date` | date | NOT NULL |  |
| `diagnosis` | string | NOT NULL |  |
| `diagnosis_raw` | string |  |  |
| `drug` | string |  |  |
| `dose` | string |  |  |
| `route` | string |  |  |
| `course_days` | int |  |  |
| `milk_withdrawal_days` | int | NOT NULL |  |
| `withdrawal_until` | date |  | последний день, когда молоко нельзя сдавать |
| `vet` | string |  |  |
| `match_method` | string |  | inv — по номеру; evidence — по кличке и свидетельствам; manual — решение специалиста |
| `match_confidence` | float |  |  |
| `source_sheet` | string |  | лист исходного Excel |
| `source_row` | int |  | строка исходного Excel |
| `created_by_id` | int | FK → `users.id` | кто внёс запись в системе (ссылка на users) |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_treatments_animal_date` (animal_id, date); `ix_treatments_withdrawal_until` (withdrawal_until)

### `usage_events` — Использование функций (открытия и оценки AI-сводки)

Использование функций (не изменение данных): открытия AI-сводки и их оценки.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `ts` | datetime | NOT NULL |  |
| `user_id` | int | FK → `users.id` |  |
| `role` | string |  |  |
| `kind` | string | NOT NULL |  |
| `animal_id` | int | FK → `animals.id` |  |
| `engine` | string |  |  |
| `feedback` | string |  |  |
| `feedback_at` | datetime |  |  |

Индексы: `ix_usage_kind_ts` (kind, ts)

### `vet_procedures` — Плановые вакцинации и исследования

Откуда пришла запись: строка исходного Excel или ручной ввод пользователя.

| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | int | PK |  |
| `animal_id` | int | FK → `animals.id`, NOT NULL |  |
| `date` | date | NOT NULL |  |
| `kind` | string | NOT NULL |  |
| `title` | string | NOT NULL |  |
| `is_test` | bool | NOT NULL |  |
| `drug` | string |  |  |
| `batch` | string |  |  |
| `result` | string |  |  |
| `result_raw` | string |  |  |
| `source_sheet` | string |  | лист исходного Excel |
| `source_row` | int |  | строка исходного Excel |
| `created_by_id` | int | FK → `users.id` | кто внёс запись в системе (ссылка на users) |
| `created_at` | datetime | NOT NULL |  |

Индексы: `ix_vet_procedures_animal_date` (animal_id, date)
