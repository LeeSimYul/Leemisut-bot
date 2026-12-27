"""
복원 연습 (예약 작업, 매달 1일 05:00 · 설치 직후 한 번).

최신 일간 백업을 작업 폴더로 복사해, 그 사본을 봇과 같은 방식(Database)으로 엽니다.
- 표마다 해시가 manifest 와 같은지
- 읽기: 유저 수, 단어 검색, 문장 수, 오답노트
- 쓰기(사본에만): 출석, 퀴즈 기록, 문장 제출
끝나면 사본을 지웁니다. 원본 백업 파일과 Supabase 에는 손대지 않습니다.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from database import KST, Database
from ops.alerts import Alert, default_sink
from ops.backup import read_manifest
from ops.paths import backup_root, guard_dir
from ops.retention import DAILY_DIR, NAME_PATTERN, manifest_name
from ops.snapshot import read_tables

log = logging.getLogger(__name__)

DRILL_USER_ID = 1  # 디스코드 ID(17~19자리)와 겹칠 수 없는 값
DRILL_FILE = "drill-result.json"
WORK_DIR = "drill-work"
FAILED_TITLE = "복원 연습이 오래됐거나 실패했어요"
NO_BACKUP = "백업 없음"
ERROR_TEXT_LIMIT = 300
SIDE_FILE_SUFFIXES = ("", "-journal", "-wal", "-shm")


@dataclass(frozen=True)
class DrillResult:
    ok: bool
    checks: dict[str, bool]
    error: str | None
    backup: str | None
    at: str


def _latest_backup(root: Path) -> Path | None:
    daily = root / DAILY_DIR
    if not daily.is_dir():
        return None
    names = sorted(p.name for p in daily.iterdir() if p.is_file() and NAME_PATTERN.match(p.name))
    return daily / names[-1] if names else None


def _hashes_match(copy: Path, manifest: dict[str, Any]) -> bool:
    expected = manifest.get("tables")
    if not isinstance(expected, dict) or not expected:
        return False
    actual = read_tables(copy)
    return all(
        isinstance(info, dict) and name in actual
        and actual[name].rows == info.get("rows") and actual[name].digest == info.get("sha256")
        for name, info in expected.items()
    )


def _manifest_rows(manifest: dict[str, Any], table: str) -> int | None:
    info = manifest.get("tables", {}).get(table)
    return info.get("rows") if isinstance(info, dict) else None


async def _read_checks(db: Database, manifest: dict[str, Any]) -> tuple[dict[str, bool], Any, Any]:
    checks: dict[str, bool] = {}
    users = await db.backend.fetch_one("SELECT count(*) FROM users")
    checks["user_count"] = users is not None and users[0] == _manifest_rows(manifest, "users")

    first_word = await db.backend.fetch_one(
        "SELECT word_id, word_name FROM sign_words ORDER BY word_id LIMIT 1")
    checks["word_search"] = bool(first_word) and len(
        await db.search_words_exact(first_word["word_name"])) >= 1

    sentences = await db.get_sentences()
    checks["sentence_count"] = len(sentences) == _manifest_rows(manifest, "sign_sentences")

    noted = await db.backend.fetch_one(
        "SELECT user_id FROM user_quiz_notes WHERE is_mastered = 0 LIMIT 1")
    if noted is not None:  # 오답노트가 있는 유저가 있을 때만 확인합니다
        checks["wrong_words"] = len(await db.get_user_wrong_words(noted[0], limit=None)) >= 1
    return checks, first_word, sentences


async def _write_checks(db: Database, today: date, first_word: Any, sentences: Any) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    claimed, _ = await db.claim_daily(DRILL_USER_ID, today, 1, 1)
    checks["claim_daily"] = claimed
    if first_word:
        await db.log_quiz_attempt(DRILL_USER_ID, first_word["word_id"], True)
        logged = await db.backend.fetch_one(
            "SELECT count(*) FROM quiz_logs WHERE user_id = ?", (DRILL_USER_ID,))
        checks["quiz_log"] = logged is not None and logged[0] == 1
    if sentences:
        rewarded, _, _ = await db.record_sentence_submission(
            DRILL_USER_ID, sentences[0]["id"], "복원 연습", today, points=1, exp=1)
        checks["sentence_submission"] = rewarded
    return checks


async def _exercise_copy(copy: Path, manifest: dict[str, Any], today: date) -> dict[str, bool]:
    checks = {"hashes": _hashes_match(copy, manifest)}
    # dsn="" : 환경에 DATABASE_URL 이 있어도 사본(SQLite)만 엽니다.
    db = Database(copy, dsn="", seed_mock=False)
    await db.connect()
    try:
        read, first_word, sentences = await _read_checks(db, manifest)
        checks.update(read)
        checks.update(await _write_checks(db, today, first_word, sentences))
    finally:
        await db.close()
    return checks


def _remove_copy(copy: Path) -> None:
    for suffix in SIDE_FILE_SUFFIXES:
        copy.with_name(copy.name + suffix).unlink(missing_ok=True)


async def run_drill(root: Path, work_dir: Path, *, today: date) -> DrillResult:
    at = datetime.now(KST).isoformat(timespec="seconds")
    backup = _latest_backup(root)
    if backup is None:
        return DrillResult(False, {}, NO_BACKUP, None, at)

    manifest = read_manifest(backup.with_name(manifest_name(backup.name)))
    work_dir.mkdir(parents=True, exist_ok=True)
    copy = work_dir / f"drill-{backup.name}"
    checks: dict[str, bool] = {}
    try:
        shutil.copy2(backup, copy)
        checks = await _exercise_copy(copy, manifest, today)
    except Exception as exc:  # 망가진 파일, 스키마 문제 등
        log.warning("복원 연습 실패: %s", type(exc).__name__)
        return DrillResult(False, checks, f"{type(exc).__name__}: {exc}"[:ERROR_TEXT_LIMIT],
                           backup.name, at)
    finally:
        _remove_copy(copy)

    failed = [name for name, passed in checks.items() if not passed]
    error = f"확인 실패: {', '.join(failed)}" if failed else None
    return DrillResult(not failed, checks, error, backup.name, at)


def _write_result(path: Path, result: DrillResult) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(asdict(result), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


async def main_async() -> int:
    guard = guard_dir()
    result = await run_drill(backup_root(), guard / WORK_DIR, today=datetime.now(KST).date())
    _write_result(guard / DRILL_FILE, result)
    if not result.ok:
        default_sink().emit(Alert("medium", FAILED_TITLE,
                                  f"{result.error} (백업: {result.backup or '없음'})"))
    log.info("복원 연습 %s: %s", "성공" if result.ok else "실패", result.backup)
    return 0 if result.ok else 1


def main() -> int:
    return asyncio.run(main_async())
