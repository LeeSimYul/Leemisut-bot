"""ops/data_health.py - 백업 파일의 데이터 이상 검사 (음수 포인트, 고아 기록, 미래 날짜 등)."""
from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from database import KST
from ops.data_health import MISSING_IMAGES_JUMP, check_snapshot_health
from ops.snapshot import take_snapshot

TODAY = datetime.now(KST).date()
FUTURE = (TODAY + timedelta(days=30)).isoformat()
SEEDED_MISSING_IMAGES = 4  # MOCK_SIGN_WORDS 4개 모두 이미지 없음


@pytest.fixture
def snapshot_file(seeded_db: Any, run: Any, tmp_path: Path) -> Path:
    path = tmp_path / "health.sqlite"
    assert run(take_snapshot(seeded_db.backend, path)).ok
    return path


def plant(path: Path, *statements: str) -> None:
    conn = sqlite3.connect(path)
    try:
        for statement in statements:
            conn.execute(statement)
        conn.commit()
    finally:
        conn.close()


def test_health_clean(snapshot_file: Path) -> None:
    findings, missing = check_snapshot_health(
        snapshot_file, today=TODAY, previous_missing_images=SEEDED_MISSING_IMAGES)
    assert findings == []
    assert missing == SEEDED_MISSING_IMAGES


def test_first_run_skips_jump_check(snapshot_file: Path) -> None:
    findings, _ = check_snapshot_health(snapshot_file, today=TODAY, previous_missing_images=None)
    assert findings == []


IMAGELESS_WORDS = ";".join(
    f"INSERT INTO sign_words (word_name, meaning, video_url) VALUES ('w{i}', 'm', 'v{i}')"
    for i in range(MISSING_IMAGES_JUMP)
).split(";")

ANOMALIES: dict[str, tuple[str, ...]] = {
    "negative_points": ("UPDATE users SET points = -1 WHERE user_id = 101",),
    "orphan_bookmarks": (
        "INSERT INTO user_bookmarks (user_id, word_id, created_at) "
        "VALUES (101, 9999, '2026-12-12T00:00:00+00:00')",
    ),
    "orphan_notes": (
        "INSERT INTO user_quiz_notes (user_id, word_id, wrong_count, is_mastered, last_wrong_at) "
        "VALUES (101, 9999, 1, 0, '2026-12-12T00:00:00+00:00')",
    ),
    "future_dates": (f"UPDATE users SET last_quiz_date = '{FUTURE}' WHERE user_id = 101",),
    "bad_date_text": ("UPDATE users SET last_daily_date = '12/13/2026' WHERE user_id = 102",),
    # 3 → 4 + 50 = 54: 51개 늘어남 (기준 50개 초과)
    "missing_images_jump": tuple(IMAGELESS_WORDS),
}


@pytest.mark.parametrize("code", sorted(ANOMALIES))
def test_each_anomaly_found_once(snapshot_file: Path, code: str) -> None:
    plant(snapshot_file, *ANOMALIES[code])
    previous = SEEDED_MISSING_IMAGES - 1 if code == "missing_images_jump" else SEEDED_MISSING_IMAGES

    findings, _ = check_snapshot_health(snapshot_file, today=TODAY, previous_missing_images=previous)

    assert [f.code for f in findings] == [code]
    assert findings[0].count >= 1
    assert findings[0].message  # 사람이 읽을 한국어 설명


def test_jump_of_exactly_50_is_fine(snapshot_file: Path) -> None:
    plant(snapshot_file, *IMAGELESS_WORDS)  # 4 → 54
    findings, missing = check_snapshot_health(
        snapshot_file, today=TODAY, previous_missing_images=SEEDED_MISSING_IMAGES)
    assert missing == SEEDED_MISSING_IMAGES + MISSING_IMAGES_JUMP
    assert findings == []


def test_future_created_at_found(snapshot_file: Path) -> None:
    plant(snapshot_file,
          "INSERT INTO sentence_submissions (sentence_id, user_id, submission_text, created_at) "
          f"VALUES (1, 101, '안녕', '{FUTURE}T00:00:00+00:00')")
    findings, _ = check_snapshot_health(snapshot_file, today=TODAY,
                                        previous_missing_images=SEEDED_MISSING_IMAGES)
    assert [(f.code, f.count) for f in findings] == [("future_dates", 1)]


def test_tomorrow_is_not_future(snapshot_file: Path) -> None:
    tomorrow = (TODAY + timedelta(days=1)).isoformat()
    plant(snapshot_file, f"UPDATE users SET last_daily_date = '{tomorrow}' WHERE user_id = 101")
    findings, _ = check_snapshot_health(snapshot_file, today=TODAY,
                                        previous_missing_images=SEEDED_MISSING_IMAGES)
    assert findings == []


def test_null_dates_are_fine(snapshot_file: Path) -> None:
    plant(snapshot_file, "UPDATE users SET last_quiz_date = NULL, last_daily_date = NULL")
    findings, _ = check_snapshot_health(snapshot_file, today=date(2026, 12, 13),
                                        previous_missing_images=None)
    assert [f.code for f in findings if f.code == "bad_date_text"] == []
