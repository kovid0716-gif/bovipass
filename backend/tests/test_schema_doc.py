from app.config import PROJECT_DIR
from app.schema_doc import build


def test_db_schema_doc_is_up_to_date():
    """docs/DB_SCHEMA.md должен совпадать с моделями. Если тест упал — выполните
    `python -m app.schema_doc` в папке backend и закоммитьте обновлённый файл."""
    doc = (PROJECT_DIR / "docs" / "DB_SCHEMA.md").read_text(encoding="utf-8")
    assert doc == build()
