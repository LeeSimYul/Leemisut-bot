"""복원 도구(migrate_to_cloud.TABLES)가 실제 스키마의 표 · 열을 빠짐없이 옮기는지 (G7)."""
import re
import sqlite3
from pathlib import Path
from typing import Sequence

from database import POSTGRES_SCHEMA, SQLITE_SCHEMA
from migrate_to_cloud import TABLES

REPO_DIR = Path(__file__).resolve().parents[1]
CREATE_TABLE = re.compile(r"CREATE TABLE IF NOT EXISTS (\w+)\s*\(", re.IGNORECASE)
NOT_A_COLUMN = ("CONSTRAINT", "PRIMARY", "UNIQUE", "CHECK")
# 감시 · 백업용 표라 복원 대상이 아닙니다. (봇이 5분 안에 다시 채웁니다)
NOT_MIGRATED = {"bot_health"}


def strip_comments(sql: str) -> str:
    return "\n".join(line.split("--", 1)[0] for line in sql.splitlines())


def postgres_columns(statements: Sequence[str]) -> dict[str, list[str]]:
    """CREATE TABLE 본문의 줄마다 첫 단어를 열 이름으로 모읍니다. (제약 조건 줄은 뺍니다)"""
    tables: dict[str, list[str]] = {}
    for statement in statements:
        statement = strip_comments(statement)
        match = CREATE_TABLE.search(statement)
        if not match:
            continue
        body = statement[match.end():statement.rindex(")")]
        columns = []
        for line in body.splitlines():
            line = line.strip()
            if not line or line.upper().startswith(NOT_A_COLUMN):
                continue
            columns.append(line.split()[0])
        tables[match.group(1)] = columns
    return tables


def sqlite_columns() -> dict[str, list[str]]:
    conn = sqlite3.connect(":memory:")
    try:
        for statement in SQLITE_SCHEMA:
            conn.execute(statement)
        names = [row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        )]
        return {name: [row[1] for row in conn.execute(f"PRAGMA table_info({name})")] for name in names}
    finally:
        conn.close()


def sql_file_statements() -> list[str]:
    text = strip_comments((REPO_DIR / "sql" / "schema_postgres.sql").read_text(encoding="utf-8"))
    return [part for part in text.split(";") if part.strip()]


def test_sqlite_and_postgres_columns_match():
    postgres = postgres_columns(POSTGRES_SCHEMA)
    sqlite = sqlite_columns()
    assert set(postgres) == set(sqlite)
    for table, columns in postgres.items():
        assert sqlite[table] == columns, table


def test_sql_file_matches_code():
    assert postgres_columns(sql_file_statements()) == postgres_columns(POSTGRES_SCHEMA)


def test_migration_covers_every_table():
    assert {spec.name for spec in TABLES} | NOT_MIGRATED == set(postgres_columns(POSTGRES_SCHEMA))


def test_migration_columns_complete():
    schema = postgres_columns(POSTGRES_SCHEMA)
    for spec in TABLES:
        assert set(spec.columns) == set(schema[spec.name]), spec.name


def test_words_before_sentences_before_records():
    order = [spec.name for spec in TABLES]
    assert order.index("sign_words") < order.index("sign_sentences") < order.index("sentence_submissions")
