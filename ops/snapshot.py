"""
표 12개를 SQLite 파일 하나로 떠서, 다시 읽어 행 수와 해시가 원본과 같은지 확인합니다.

1. dest 이름의 .partial 파일에 씁니다. (봇과 같은 SQLite 스키마)
2. 그 파일을 읽기 전용으로 다시 열어, 같은 순서로 읽은 행 수 · 해시를 원본과 비교합니다.
3. 모두 같으면 dest 로 바꿔 놓고, 하나라도 다르면 .partial 을 지우고 다른 표 이름을 돌려줍니다.
"""
from __future__ import annotations

import hashlib
import os
import sqlite3
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database import Backend, Database
from migrate_to_cloud import TableSpec, insert_sql
from ops.tables import ORDER_BY, backup_specs

NULL_MARK = "\x00"  # NULL 과 빈 글자("")를 구분합니다
FIELD_SEP = "\x1f"
ROW_SEP = "\x1e"
SIDE_FILE_SUFFIXES = ("", "-journal", "-wal", "-shm")


def normalize_value(value: Any) -> Any:
    """시각은 UTC ISO 글자로 맞춥니다 (Postgres 는 datetime, SQLite 는 글자로 돌려주기 때문)."""
    if isinstance(value, datetime):
        if value.utcoffset() is None:
            raise ValueError(f"시간대(tz)가 없는 시각은 백업할 수 없습니다: {value!r}")
        return value.astimezone(timezone.utc).isoformat()
    return value


def table_digest(rows: Iterable[Sequence[Any]]) -> str:
    digest = hashlib.sha256()
    for row in rows:
        line = FIELD_SEP.join(NULL_MARK if value is None else str(value) for value in row)
        digest.update((line + ROW_SEP).encode("utf-8"))
    return digest.hexdigest()


@dataclass(frozen=True)
class TableResult:
    rows: int
    digest: str


@dataclass(frozen=True)
class SnapshotResult:
    tables: dict[str, TableResult]
    mismatches: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.mismatches


def _select_sql(spec: TableSpec) -> str:
    return (
        f"SELECT {', '.join(spec.columns)} FROM {spec.name} "
        f"ORDER BY {', '.join(ORDER_BY[spec.name])}"
    )


async def fetch_table(source: Backend, spec: TableSpec) -> list[tuple]:
    rows = await source.fetch_all(_select_sql(spec))
    return [tuple(normalize_value(value) for value in row) for row in rows]


async def _write_partial(source: Backend, partial: Path) -> dict[str, TableResult]:
    """원본을 읽어 partial 에 쓰고, 원본 기준 행 수 · 해시를 돌려줍니다."""
    # dsn="" : 환경에 DATABASE_URL 이 있어도 백업 파일은 반드시 SQLite 로 씁니다.
    dest = Database(partial, dsn="", seed_mock=False)
    await dest.connect()
    expected: dict[str, TableResult] = {}
    try:
        for spec in backup_specs():
            rows = await fetch_table(source, spec)
            if rows:
                async with dest.backend.transaction():
                    await dest.backend.execute_many(insert_sql(spec.name, spec.columns), rows)
            expected[spec.name] = TableResult(len(rows), table_digest(rows))
        # WAL 을 끄고 파일 하나로 만듭니다 (읽기 전용으로 열기 쉽고, 옮겨도 깨지지 않음).
        await dest.backend.execute("PRAGMA journal_mode=DELETE")
    finally:
        await dest.close()
    return expected


def read_tables(partial: Path) -> dict[str, TableResult]:
    conn = sqlite3.connect(partial.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        actual: dict[str, TableResult] = {}
        for spec in backup_specs():
            rows = conn.execute(_select_sql(spec)).fetchall()
            actual[spec.name] = TableResult(len(rows), table_digest(rows))
        return actual
    finally:
        conn.close()


def _remove_partial(partial: Path) -> None:
    for suffix in SIDE_FILE_SUFFIXES:
        partial.with_name(partial.name + suffix).unlink(missing_ok=True)


async def take_snapshot(source: Backend, dest: Path) -> SnapshotResult:
    partial = dest.with_suffix(".partial")
    dest.parent.mkdir(parents=True, exist_ok=True)
    _remove_partial(partial)  # 지난번에 중간에 멈춘 찌꺼기
    try:
        expected = await _write_partial(source, partial)
        actual = read_tables(partial)
    except BaseException:
        _remove_partial(partial)
        raise

    mismatches = tuple(name for name, result in expected.items() if actual.get(name) != result)
    if mismatches:
        _remove_partial(partial)
        return SnapshotResult(expected, mismatches)
    os.replace(partial, dest)  # 같은 날 다시 돌리면 그날 파일을 새 것으로 바꿉니다
    return SnapshotResult(expected, ())
