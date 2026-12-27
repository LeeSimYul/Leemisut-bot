"""
읽기 전용 계정 점검: 표 12개를 모두 읽을 수 있고, 쓰기는 거부되는지 봅니다.

설치 직후 사용자가 직접 돌립니다:  python ops\\run_job.py check-reader
출력은 표 이름과 행 수뿐입니다. 학생 데이터 값과 DB 주소는 출력하지 않습니다.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from database import Backend, PostgresBackend
from ops.secret_store import ReaderSecretMissing, load_reader_dsn
from ops.tables import backup_specs

log = logging.getLogger(__name__)

READER_TABLES: tuple[str, ...] = tuple(spec.name for spec in backup_specs())
# 쓰기 거부로 볼 오류: 권한 없음 / 읽기 전용 트랜잭션 (leemisut_reader 는 기본이 읽기 전용)
REJECTED_SQLSTATES = frozenset({"42501", "25006"})
PROBE_SQL = (
    "INSERT INTO bot_health "
    "(id, last_beat, started_at, version, db_kind, admin_count, guild_count, discord_py) "
    "VALUES (1, ?, ?, ?, ?, ?, ?, ?)"
)
ERROR_TEXT_LIMIT = 200


@dataclass(frozen=True)
class ReaderCheck:
    row_counts: dict[str, int]
    write_rejected: bool
    error: str | None


class _UndoProbe(Exception):
    """시험 쓰기가 받아들여졌을 때 트랜잭션을 되돌리려고 던집니다."""


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {str(exc)[:ERROR_TEXT_LIMIT]}"


async def _probe_write(backend: Backend) -> tuple[bool, str | None]:
    """(쓰기가 거부되었나, 뜻밖의 오류). 쓰기가 되어 버리면 바로 되돌립니다."""
    now: Any = datetime.now(timezone.utc)
    if backend.dialect != "postgres":
        now = now.isoformat()  # SQLite 에는 글자로 (database.record_heartbeat 와 같음)
    params = (now, now, "reader-check", "probe", 0, 0, "probe")
    try:
        async with backend.transaction():
            await backend.execute(PROBE_SQL, params)
            raise _UndoProbe
    except _UndoProbe:
        return False, None
    except Exception as exc:  # 거부가 정상. 거부가 아닌 오류는 그대로 보고합니다
        if getattr(exc, "sqlstate", None) in REJECTED_SQLSTATES:
            return True, None
        return False, _describe(exc)


async def check_reader(backend: Backend) -> ReaderCheck:
    counts: dict[str, int] = {}
    try:
        for table in READER_TABLES:
            row = await backend.fetch_one(f"SELECT count(*) FROM {table}")
            counts[table] = int(row[0]) if row is not None else 0
    except Exception as exc:  # 표 하나라도 못 읽으면 그 자리에서 멈추고 보고합니다
        return ReaderCheck(counts, False, _describe(exc))
    write_rejected, error = await _probe_write(backend)
    return ReaderCheck(counts, write_rejected, error)


def reader_ok(check: ReaderCheck) -> bool:
    return (
        check.error is None
        and check.write_rejected
        and set(check.row_counts) == set(READER_TABLES)
    )


def _print_report(check: ReaderCheck) -> None:
    print("읽기 계정 점검 결과")
    for table in READER_TABLES:
        count = check.row_counts.get(table)
        print(f"  {table}: {count}" if count is not None else f"  {table}: 읽지 못함")
    print(f"  쓰기 거부: {'예' if check.write_rejected else '아니오'}")
    if check.error:
        print(f"  오류: {check.error}")


async def main_async() -> int:
    try:
        dsn = load_reader_dsn()
    except ReaderSecretMissing as exc:
        print(f"[확인 필요] {exc}")
        return 1

    backend = PostgresBackend(dsn, min_size=1, max_size=1)
    try:
        await backend.connect()
        check = await check_reader(backend)
    except Exception as exc:  # 연결 실패 등. 주소는 출력하지 않습니다
        print(f"[확인 필요] DB 에 연결하지 못했습니다 ({type(exc).__name__}).")
        log.warning("읽기 계정 연결 실패: %s", type(exc).__name__)
        return 1
    finally:
        await backend.close()

    _print_report(check)
    if reader_ok(check):
        print(f"[정상] 읽기 계정이 표 {len(READER_TABLES)}개를 읽고, 쓰기는 거부됩니다.")
        return 0
    print("[확인 필요] 읽기 계정 설정을 확인해 주세요 (sql/reader_role.sql).")
    return 1


def main() -> int:
    return asyncio.run(main_async())
