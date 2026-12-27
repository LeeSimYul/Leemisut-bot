"""
백업 파일의 데이터 건강 검사. 백업이 끝난 SQLite 파일을 읽기 전용으로 열어 봅니다.

- negative_points      포인트나 경험치가 음수인 유저
- orphan_bookmarks     없는 단어를 가리키는 단어장 항목
- orphan_notes         없는 단어를 가리키는 오답노트 항목
- future_dates         오늘(KST)+1일보다 뒤의 날짜가 적힌 기록
- bad_date_text        last_quiz_date · last_daily_date 가 YYYY-MM-DD 가 아님 (NULL 은 정상)
- missing_images_jump  이미지 없는 단어가 지난 백업보다 50개 넘게 늘어남

같은 유저 중복은 기본키가 막으므로 검사하지 않습니다.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

MISSING_IMAGES_JUMP = 50
DATE_GLOB = "[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]"
# 시각이 적힌 열. 앞 10자(YYYY-MM-DD, UTC)를 날짜로 봅니다. 하루 여유를 두므로 시간대 차이는 문제없습니다.
TIMESTAMP_COLUMNS = (
    ("quiz_logs", "solved_at"),
    ("user_bookmarks", "created_at"),
    ("sentence_submissions", "created_at"),
    ("sign_sentences", "created_at"),
)


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    count: int


def _count(conn: sqlite3.Connection, sql: str, params: Sequence[Any] = ()) -> int:
    return int(conn.execute(sql, tuple(params)).fetchone()[0])


def _future_count(conn: sqlite3.Connection, limit: str) -> int:
    # 형식이 맞는 날짜만 셉니다. 형식이 틀린 것은 bad_date_text 가 셉니다.
    total = _count(
        conn,
        "SELECT count(*) FROM users WHERE (last_quiz_date GLOB ? AND last_quiz_date > ?) "
        "OR (last_daily_date GLOB ? AND last_daily_date > ?)",
        (DATE_GLOB, limit, DATE_GLOB, limit),
    )
    for table, column in TIMESTAMP_COLUMNS:
        day = f"substr({column}, 1, 10)"
        total += _count(
            conn, f"SELECT count(*) FROM {table} WHERE {day} GLOB ? AND {day} > ?",
            (DATE_GLOB, limit),
        )
    return total


def missing_image_count(conn: sqlite3.Connection) -> int:
    return _count(
        conn,
        "SELECT count(*) FROM sign_words "
        "WHERE COALESCE(image_url, '') = '' AND COALESCE(image_urls, '') = ''",
    )


def _row_checks(conn: sqlite3.Connection, today: date) -> list[Finding]:
    limit = (today + timedelta(days=1)).isoformat()
    counts = [
        ("negative_points", "포인트나 경험치가 음수인 유저가 {n}명 있어요.",
         _count(conn, "SELECT count(*) FROM users WHERE points < 0 OR exp < 0")),
        ("orphan_bookmarks", "없는 단어를 가리키는 단어장 항목이 {n}개 있어요.",
         _count(conn, "SELECT count(*) FROM user_bookmarks b WHERE NOT EXISTS "
                      "(SELECT 1 FROM sign_words w WHERE w.word_id = b.word_id)")),
        ("orphan_notes", "없는 단어를 가리키는 오답노트 항목이 {n}개 있어요.",
         _count(conn, "SELECT count(*) FROM user_quiz_notes q WHERE NOT EXISTS "
                      "(SELECT 1 FROM sign_words w WHERE w.word_id = q.word_id)")),
        ("future_dates", "미래 날짜가 적힌 기록이 {n}개 있어요.", _future_count(conn, limit)),
        ("bad_date_text", "출석·퀴즈 날짜가 YYYY-MM-DD 형식이 아닌 유저가 {n}명 있어요.",
         _count(conn, "SELECT count(*) FROM users WHERE "
                      "(last_quiz_date IS NOT NULL AND NOT last_quiz_date GLOB ?) OR "
                      "(last_daily_date IS NOT NULL AND NOT last_daily_date GLOB ?)",
                (DATE_GLOB, DATE_GLOB))),
    ]
    return [Finding(code, message.format(n=n), n) for code, message, n in counts if n > 0]


def check_snapshot_health(
    path: Path, *, today: date, previous_missing_images: int | None
) -> tuple[list[Finding], int]:
    """(발견한 이상 목록, 이번 '이미지 없는 단어 수'). today 는 KST 날짜입니다."""
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        findings = _row_checks(conn, today)
        missing = missing_image_count(conn)
    finally:
        conn.close()

    if previous_missing_images is not None and missing - previous_missing_images > MISSING_IMAGES_JUMP:
        jump = missing - previous_missing_images
        findings.append(Finding(
            "missing_images_jump",
            f"이미지 없는 단어가 {previous_missing_images}개에서 {missing}개로 {jump}개 늘었어요.",
            jump,
        ))
    return findings, missing
