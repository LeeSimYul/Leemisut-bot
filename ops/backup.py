"""
매일 백업 (예약 작업, 04:00).

1. 읽기 전용 계정으로 표 12개를 daily\\leemisut-YYMMDD.sqlite 로 뜨고 검증합니다.
2. 같은 이름의 .manifest.json 에 행 수 · 해시 · 봇 버전 · 데이터 점검 결과를 적습니다.
3. 보관 정리(일간 30, 월간 12)를 합니다.
4. 실패하면 주의 알림 '백업 실패' (새벽에 휴대폰을 울리지 않으려고 높음이 아님).
   데이터 점검에서 새로 생기거나 늘어난 이상이 있으면 주의 알림 '데이터 점검: N건'.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sqlite3
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from database import KST, Backend, PostgresBackend
from ops.alerts import Alert, AlertSink, default_sink
from ops.data_health import Finding, check_snapshot_health
from ops.paths import backup_root
from ops.retention import (
    DAILY_DIR,
    MONTHLY_DIR,
    apply_retention,
    list_names,
    manifest_name,
    plan_retention,
)
from ops.secret_store import ReaderSecretMissing, load_reader_dsn
from ops.snapshot import SnapshotResult, take_snapshot

log = logging.getLogger(__name__)

FAILED_TITLE = "백업 실패"
CLEANUP_FAILED_TITLE = "백업 정리 실패"
MANIFEST_PATTERN = re.compile(r"^leemisut-\d{6}\.manifest\.json$")
ERROR_TEXT_LIMIT = 300
RETRY_NOTE = "다음 예정 시각에 다시 시도합니다."


@dataclass(frozen=True)
class BackupOutcome:
    ok: bool
    path: Path | None
    findings: tuple[Finding, ...]
    error: str | None


def backup_name(today: date) -> str:
    return f"leemisut-{today:%y%m%d}.sqlite"


def read_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def previous_manifest(daily: Path, current_name: str) -> dict[str, Any]:
    """오늘 것보다 앞선 가장 최근 manifest. 없으면 {}."""
    current = manifest_name(current_name)
    earlier = sorted(
        path for path in daily.glob("leemisut-*.manifest.json")
        if MANIFEST_PATTERN.match(path.name) and path.name < current
    )
    return read_manifest(earlier[-1]) if earlier else {}


def _bot_version(path: Path) -> str:
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        row = conn.execute("SELECT version FROM bot_health WHERE id = 1").fetchone()
    finally:
        conn.close()
    return str(row[0]) if row and row[0] else "unknown"


def _new_or_worse(findings: list[Finding], previous: Any) -> list[Finding]:
    """지난 백업보다 새로 생겼거나 늘어난 이상만. 그대로인 이상은 manifest 에만 남깁니다."""
    before: dict[str, int] = {}
    if isinstance(previous, list):
        for item in previous:
            if isinstance(item, dict) and isinstance(item.get("count"), int):
                before[str(item.get("code"))] = item["count"]
    return [f for f in findings if f.count > before.get(f.code, 0)]


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def _failed(sink: AlertSink, error: str, detail: str) -> BackupOutcome:
    log.error("백업 실패: %s", error)
    sink.emit(Alert("medium", FAILED_TITLE, detail))
    return BackupOutcome(False, None, (), error[:ERROR_TEXT_LIMIT])


def _manifest(result: SnapshotResult, dest: Path, started: float, missing: int,
              findings: list[Finding]) -> dict[str, Any]:
    return {
        "created_at": datetime.now(KST).isoformat(timespec="seconds"),
        "bot_version": _bot_version(dest),
        "seconds": round(time.monotonic() - started, 1),
        "tables": {name: {"rows": r.rows, "sha256": r.digest} for name, r in result.tables.items()},
        "missing_images": missing,
        "findings": [asdict(f) for f in findings],
    }


def _cleanup(root: Path, sink: AlertSink) -> None:
    try:
        plan = plan_retention(list_names(root / DAILY_DIR), list_names(root / MONTHLY_DIR))
        apply_retention(root, plan)
    except OSError as exc:  # 백업 자체는 끝났으므로 실패로 치지 않고 알리기만 합니다
        log.warning("보관 정리 실패: %s", type(exc).__name__)
        sink.emit(Alert("medium", CLEANUP_FAILED_TITLE,
                        f"오래된 백업을 정리하지 못했습니다 ({type(exc).__name__}). 디스크 공간을 확인해 주세요."))


async def run_backup(source: Backend, *, root: Path, today: date, sink: AlertSink) -> BackupOutcome:
    started = time.monotonic()
    daily = root / DAILY_DIR
    name = backup_name(today)
    dest = daily / name
    try:
        daily.mkdir(parents=True, exist_ok=True)
        (root / MONTHLY_DIR).mkdir(parents=True, exist_ok=True)
        previous = previous_manifest(daily, name)
        result = await take_snapshot(source, dest)
    except Exception as exc:  # 원본 끊김, 디스크 문제 등
        return _failed(sink, f"{type(exc).__name__}: {exc}",
                       f"원본을 읽거나 백업 파일을 쓰지 못했습니다 ({type(exc).__name__}). {RETRY_NOTE}")
    if not result.ok:
        tables = ", ".join(result.mismatches)
        return _failed(sink, f"mismatch: {tables}",
                       f"다시 읽은 값이 원본과 달라 백업 파일을 남기지 않았습니다 (표: {tables}). {RETRY_NOTE}")

    try:
        last_missing = previous.get("missing_images")
        findings, missing = check_snapshot_health(
            dest, today=today,
            previous_missing_images=last_missing if isinstance(last_missing, int) else None,
        )
        _write_json_atomic(daily / manifest_name(name), _manifest(result, dest, started, missing, findings))
    except (OSError, sqlite3.Error) as exc:
        return _failed(sink, f"{type(exc).__name__}: {exc}",
                       f"백업 파일은 만들었지만 점검 기록(manifest)을 쓰지 못했습니다 ({type(exc).__name__}). {RETRY_NOTE}")

    _cleanup(root, sink)
    worse = _new_or_worse(findings, previous.get("findings"))
    if worse:
        sink.emit(Alert("medium", f"데이터 점검: {len(worse)}건", "\n".join(f.message for f in worse)))
    log.info("백업 완료: %s (%.1f초, 이상 %d건)", dest.name, time.monotonic() - started, len(findings))
    return BackupOutcome(True, dest, tuple(findings), None)


async def main_async() -> int:
    sink = default_sink()
    root = backup_root()
    try:
        (root / DAILY_DIR).mkdir(parents=True, exist_ok=True)
        (root / MONTHLY_DIR).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        sink.emit(Alert("medium", FAILED_TITLE,
                        f"백업 폴더를 만들 수 없습니다 ({root}, {type(exc).__name__}). "
                        "백업 드라이브가 연결되어 있는지 확인해 주세요."))
        return 1
    try:
        dsn = load_reader_dsn()
    except ReaderSecretMissing as exc:
        sink.emit(Alert("medium", FAILED_TITLE, str(exc)))
        return 1

    source = PostgresBackend(dsn, min_size=1, max_size=1)
    try:
        await source.connect()
    except Exception as exc:  # 연결 실패. 주소는 남기지 않습니다
        await source.close()
        sink.emit(Alert("medium", FAILED_TITLE,
                        f"DB 에 연결하지 못했습니다 ({type(exc).__name__}). {RETRY_NOTE}"))
        return 1
    try:
        outcome = await run_backup(source, root=root, today=datetime.now(KST).date(), sink=sink)
    finally:
        await source.close()
    return 0 if outcome.ok else 1


def main() -> int:
    return asyncio.run(main_async())
