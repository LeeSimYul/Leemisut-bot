"""/내기록삭제 - 기록을 빠짐없이 지우고, 복구한 백업에서도 다시 지우는지."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from database import DELETION_KEEP_DAYS, SQLITE_SCHEMA, USER_DATA_TABLES, Database

ME, OTHER = 101, 202
TODAY = datetime.now(timezone(timedelta(hours=9))).date()


async def fill(db: Database, user_id: int) -> None:
    words = await db.get_random_words(2)
    first, second = (int(w["word_id"]) for w in words)
    await db.claim_daily(user_id, TODAY, 5, 5)
    await db.record_quiz_wrong(user_id, first)
    await db.record_quiz_reward(user_id, second, TODAY, points=10, exp=10, max_daily_rewards=10)
    await db.toggle_bookmark(user_id, first)
    await db.record_sentence_submission(user_id, 1, "[안녕]", TODAY, points=10, exp=15)
    await db.record_lesson_answer(user_id, 1, second, True, TODAY, goal=1, points=10, exp=10)


async def rows_of(db: Database, user_id: int) -> dict[str, int]:
    result = {}
    for table in ("users", *USER_DATA_TABLES):
        row = await db.backend.fetch_one(f"SELECT COUNT(*) AS n FROM {table} WHERE user_id = ?", (user_id,))
        result[table] = int(row["n"])
    return result


# ── DB ─────────────────────────────────────────────────────────
def test_every_table_with_user_id_is_covered() -> None:
    """회원 기록 표를 새로 만들고 삭제 목록에 넣는 걸 잊으면 여기서 실패합니다."""
    conn = sqlite3.connect(":memory:")
    for statement in SQLITE_SCHEMA:
        conn.execute(statement)
    names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    with_user = {n for n in names if any(c[1] == "user_id" for c in conn.execute(f"PRAGMA table_info({n})"))}
    conn.close()
    assert with_user == {"users", "deletion_requests", *USER_DATA_TABLES}


async def test_delete_removes_only_my_rows(db) -> None:
    await fill(db, ME)
    await fill(db, OTHER)
    before = await rows_of(db, OTHER)
    expected = {
        "quiz_logs": 2, "user_quiz_notes": 1, "user_bookmarks": 1, "sentence_submissions": 1, "lesson_answers": 1,
    }
    assert await db.get_user_data_counts(ME) == expected

    assert await db.delete_user_data(ME) == expected

    assert set((await rows_of(db, ME)).values()) == {0}
    assert await rows_of(db, OTHER) == before
    requests = await db.get_deletion_requests()
    assert [int(r["user_id"]) for r in requests] == [ME]


async def test_failure_midway_deletes_nothing(db, monkeypatch) -> None:
    await fill(db, ME)
    before = await rows_of(db, ME)
    real = db.backend.execute

    async def broken(sql, params=()):
        if sql.startswith("DELETE FROM users"):
            raise RuntimeError("연결 끊김")
        return await real(sql, params)

    monkeypatch.setattr(db.backend, "execute", broken)
    with pytest.raises(RuntimeError):
        await db.delete_user_data(ME)
    monkeypatch.undo()
    assert await rows_of(db, ME) == before
    assert await db.get_deletion_requests() == []


async def test_can_start_over_after_deletion(db) -> None:
    await fill(db, ME)
    await db.delete_user_data(ME)
    granted, user = await db.claim_daily(ME, TODAY, 5, 5)
    assert granted and user["points"] == 5 and user["streak"] == 1


async def test_second_deletion_keeps_latest_time_only(db) -> None:
    await db.delete_user_data(ME, deleted_at="2026-01-01T00:00:00+00:00")
    await db.delete_user_data(ME, deleted_at="2026-02-01T00:00:00+00:00")
    await db.delete_user_data(ME, deleted_at="2026-01-15T00:00:00+00:00")  # 예전 목록을 다시 적용해도
    assert [r["deleted_at"] for r in await db.get_deletion_requests()] == ["2026-02-01T00:00:00+00:00"]


async def test_old_requests_are_purged_after_backups_expire(db) -> None:
    now = datetime(2027, 6, 1, tzinfo=timezone.utc)
    old = (now - timedelta(days=DELETION_KEEP_DAYS, minutes=1)).isoformat()
    fresh = (now - timedelta(days=DELETION_KEEP_DAYS - 1)).isoformat()
    await db.delete_user_data(ME, deleted_at=old)
    await db.delete_user_data(OTHER, deleted_at=fresh)
    assert await db.purge_deletion_requests(now) == 1
    assert [int(r["user_id"]) for r in await db.get_deletion_requests()] == [OTHER]
    assert DELETION_KEEP_DAYS >= 366


# ── 화면 ───────────────────────────────────────────────────────
def fake_interaction(user_id: int = ME) -> MagicMock:
    interaction = MagicMock()
    interaction.user = SimpleNamespace(id=user_id)
    interaction.response.defer = AsyncMock()
    interaction.response.edit_message = AsyncMock()
    interaction.edit_original_response = AsyncMock()
    interaction.followup.send = AsyncMock()
    return interaction


async def open_view(db):
    from cogs.privacy import Privacy

    interaction = fake_interaction()
    cog = Privacy(MagicMock(), db)
    await Privacy.delete_my_records.callback(cog, interaction)
    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    return interaction.followup.send.await_args.kwargs


async def test_command_shows_summary_and_deletes_nothing_yet(db) -> None:
    await fill(db, ME)
    before = await rows_of(db, ME)
    sent = await open_view(db)
    text = sent["embed"].description
    for part in (
        "포인트 35", "연속 출석 1일", "퀴즈 기록 2건", "오답노트 1개", "단어장 1개", "수어문 1건", "수업 복습 1문제",
        "되돌릴 수 없어요",
    ):
        assert part in text
    assert "토론 스레드" in text
    assert sent["ephemeral"] is True
    assert await rows_of(db, ME) == before


async def test_no_records_means_no_buttons(db) -> None:
    sent = await open_view(db)
    assert "view" not in sent
    assert "저장된 기록이 없어요" in sent["embed"].description
    assert await db.get_user(ME) is None


async def test_wrong_answers_only_member_is_not_treated_as_empty(db) -> None:
    word = (await db.get_random_words(1))[0]
    await db.record_quiz_wrong(ME, int(word["word_id"]))  # users 행이 없는 회원
    sent = await open_view(db)
    assert "퀴즈 기록 1건" in sent["embed"].description
    assert "토론 스레드" not in sent["embed"].description


async def test_confirm_deletes_once(db) -> None:
    await fill(db, ME)
    view = (await open_view(db))["view"]
    interaction = fake_interaction()
    await view.confirm.callback(interaction)
    await view.confirm.callback(fake_interaction())  # 연달아 눌러도
    assert set((await rows_of(db, ME)).values()) == {0}
    interaction.response.edit_message.assert_awaited_once()  # 먼저 버튼을 잠급니다
    assert all(item.disabled for item in view.children if not getattr(item, "url", None))
    assert "모두 지웠어요" in interaction.edit_original_response.await_args.kwargs["embed"].title


async def test_cancel_and_timeout_delete_nothing(db) -> None:
    await fill(db, ME)
    before = await rows_of(db, ME)
    view = (await open_view(db))["view"]
    await view.cancel.callback(fake_interaction())
    timed_out = (await open_view(db))["view"]
    timed_out.message = MagicMock(edit=AsyncMock())
    await timed_out.on_timeout()
    timed_out.message.edit.assert_awaited_once()
    await timed_out.confirm.callback(fake_interaction())  # 시간이 지난 뒤 눌러도
    assert await rows_of(db, ME) == before


async def test_db_error_is_told_honestly(db, monkeypatch) -> None:
    await fill(db, ME)
    view = (await open_view(db))["view"]
    monkeypatch.setattr(db, "delete_user_data", AsyncMock(side_effect=RuntimeError("x")))
    interaction = fake_interaction()
    await view.confirm.callback(interaction)
    assert "지우지 못했어요" in interaction.edit_original_response.await_args.kwargs["embed"].title


# ── 복구한 뒤 다시 지우기 (scripts/forget_users.py) ───────────────
def write_ledger(path: Path, rows: list[tuple[int, str]]) -> Path:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE deletion_requests (user_id INTEGER PRIMARY KEY, deleted_at TEXT NOT NULL)")
    conn.executemany("INSERT INTO deletion_requests VALUES (?, ?)", rows)
    conn.commit()
    conn.close()
    return path


def test_backup_time_is_read_as_kst() -> None:
    from forget_users import parse_kst

    assert parse_kst("2026-12-27 04:17") == "2026-12-26T19:17:00+00:00"
    with pytest.raises(ValueError):
        parse_kst("어제")


async def test_restored_backup_forgets_only_later_deletions(db, tmp_path) -> None:
    import forget_users

    await fill(db, ME)
    await fill(db, OTHER)
    ledger = write_ledger(tmp_path / "latest.sqlite", [
        (ME, "2026-12-27T01:00:00+00:00"),     # 백업(12-26 19:17 UTC) 뒤에 지움 → 다시 지워야 함
        (OTHER, "2026-12-20T01:00:00+00:00"),  # 백업 전에 지우고 다시 시작한 회원 → 그대로 둠
    ])
    after = forget_users.parse_kst("2026-12-27 04:17")
    targets = await forget_users.restore_targets(db, after, ledger)
    assert targets == {ME: "2026-12-27T01:00:00+00:00"}

    before = await rows_of(db, ME)
    await forget_users.forget(db, targets, apply=False)
    assert await rows_of(db, ME) == before  # 기본은 미리보기

    await forget_users.forget(db, targets, apply=True)
    assert set((await rows_of(db, ME)).values()) == {0}
    assert (await rows_of(db, OTHER))["quiz_logs"] == 2
    assert {int(r["user_id"]): r["deleted_at"] for r in await db.get_deletion_requests()} == targets


async def test_ledger_missing_table_is_an_error(db, tmp_path) -> None:
    import forget_users

    empty = tmp_path / "old.sqlite"
    sqlite3.connect(empty).close()
    with pytest.raises(forget_users.ForgetError):
        await forget_users.restore_targets(db, "2026-12-26T19:17:00+00:00", empty)
    with pytest.raises(forget_users.ForgetError):
        await forget_users.restore_targets(db, "2026-12-26T19:17:00+00:00", tmp_path / "none.sqlite")
