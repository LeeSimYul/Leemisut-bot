"""백업 대상 표 12개: 복원 도구(migrate_to_cloud)의 11개 + 하트비트 표. 표마다 정렬 열을 정해 해시를 안정시킵니다."""
from __future__ import annotations

from migrate_to_cloud import TABLES, TableSpec

# 모두 정수 열이라 Postgres 와 SQLite 의 정렬 결과가 같습니다.
ORDER_BY: dict[str, tuple[str, ...]] = {
    "users": ("user_id",),
    "sign_words": ("word_id",),
    "sign_sentences": ("id",),
    "quiz_logs": ("log_id",),
    "user_bookmarks": ("user_id", "word_id"),
    "user_quiz_notes": ("id",),
    "sentence_submissions": ("id",),
    "lessons": ("id",),
    "lesson_reviews": ("id",),
    "lesson_answers": ("review_id", "user_id", "word_id"),
    "deletion_requests": ("user_id",),
    "bot_health": ("id",),
}

BOT_HEALTH_SPEC = TableSpec(
    "bot_health",
    ("id", "last_beat", "started_at", "version", "db_kind", "admin_count", "guild_count",
     "discord_py"),
)


def backup_specs() -> tuple[TableSpec, ...]:
    return TABLES + (BOT_HEALTH_SPEC,)
