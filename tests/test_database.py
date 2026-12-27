"""database.py - SQL 변환 · 접속 문자열 · 실제 기록 동작 (SQLite)"""
from __future__ import annotations

from datetime import date

import pytest

from database import _to_dialect, load_admin_user_ids, normalize_postgres_dsn


# ── SQL 변환 ───────────────────────────────────────────────────
def test_to_dialect_numbers_placeholders_for_postgres() -> None:
    sql = "SELECT * FROM t WHERE a = ? AND b = ?"
    assert _to_dialect(sql, "postgres") == "SELECT * FROM t WHERE a = $1 AND b = $2"


def test_to_dialect_keeps_literals_untouched() -> None:
    sql = "SELECT '물음표?' , x::text FROM t WHERE y LIKE ? ESCAPE '\\'"
    assert _to_dialect(sql, "postgres") == "SELECT '물음표?' , x::text FROM t WHERE y LIKE $1 ESCAPE '\\'"
    # SQLite 에서는 캐스트만 떨어지고 리터럴 속 :: 와 ? 는 남습니다.
    assert _to_dialect("SELECT '::text?', ?::text::timestamptz", "sqlite") == "SELECT '::text?', ?"


def test_to_dialect_strips_timestamptz_cast_for_sqlite() -> None:
    # 헬스비트 기록에 쓰는 캐스트도 SQLite 에서는 떨어져야 합니다.
    assert _to_dialect("VALUES (1, ?::text::timestamptz, ?::smallint)", "sqlite") == "VALUES (1, ?, ?)"


# ── 접속 문자열 ────────────────────────────────────────────────
def test_normalize_dsn_marks_supabase_pooler_and_adds_ssl() -> None:
    dsn, pooler = normalize_postgres_dsn(
        "postgresql+asyncpg://postgres.abc:pw@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres?pgbouncer=true"
    )
    assert pooler is True
    assert dsn.startswith("postgresql://")
    assert "pgbouncer" not in dsn
    assert "sslmode=require" in dsn


def test_normalize_dsn_local_has_no_forced_ssl() -> None:
    dsn, pooler = normalize_postgres_dsn("postgres://u:p@localhost:5432/app")
    assert pooler is False
    assert "sslmode" not in dsn


def test_normalize_dsn_rejects_other_schemes() -> None:
    with pytest.raises(ValueError):
        normalize_postgres_dsn("mysql://u:p@host/db")


# ── 관리자 목록 ────────────────────────────────────────────────
def test_admin_ids_empty_means_server_admin_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADMIN_USER_IDS", raising=False)
    assert load_admin_user_ids() == frozenset()


def test_admin_ids_skip_bad_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_USER_IDS", "123, abc ,,456")
    assert load_admin_user_ids() == frozenset({123, 456})


def test_admin_ids_all_bad_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_USER_IDS", "abc,-1")
    with pytest.raises(ValueError):
        load_admin_user_ids()


# ── 실제 기록 동작 (SQLite) ─────────────────────────────────────
async def test_init_seeds_mock_words_only_when_asked(db, tmp_path) -> None:
    from database import Database

    assert await db.count_words() > 0
    empty = Database(str(tmp_path / "empty.db"), seed_mock=False)
    await empty.connect()
    try:
        assert await empty.count_words() == 0  # 운영 기본값: 더미 단어를 넣지 않음
    finally:
        await empty.close()


async def test_claim_daily_rewards_once_per_day(db) -> None:
    today = date(2026, 12, 19)
    first, user = await db.claim_daily(1, today, points=10, exp=10)
    again, user2 = await db.claim_daily(1, today, points=10, exp=10)
    assert first is True and again is False
    assert user2["points"] == user["points"] == 10


async def test_quiz_reward_respects_daily_cap(db, monkeypatch) -> None:
    # 기록 시각도 today 와 같은 날로 고정합니다. (안 그러면 테스트를 돌리는 날짜에 따라 결과가 달라집니다)
    monkeypatch.setattr("database._now_iso", lambda: "2026-12-19T03:00:00.000000+00:00")
    word = (await db.search_words("", limit=1))[0]
    today = date(2026, 12, 19)
    results = [
        await db.record_quiz_reward(7, word["word_id"], today, points=5, exp=5, max_daily_rewards=2)
        for _ in range(3)
    ]
    granted = [r[0] for r in results]
    assert granted == [True, True, False]
    assert results[-1][1] == 2  # 오늘 사용한 보상 횟수는 상한에서 멈춤

    # 한국 시간 자정(UTC 15시)을 넘기면 상한이 새로 시작됩니다
    monkeypatch.setattr("database._now_iso", lambda: "2026-12-19T15:00:00.000000+00:00")
    granted_next, used, *_ = await db.record_quiz_reward(
        7, word["word_id"], date(2026, 12, 20), points=5, exp=5, max_daily_rewards=2
    )
    assert granted_next is True and used == 1


async def test_quiz_wrong_accumulates_in_notes(db) -> None:
    word_id = (await db.search_words("", limit=1))[0]["word_id"]
    assert await db.record_quiz_wrong(7, word_id) == 1
    assert await db.record_quiz_wrong(7, word_id) == 2
    bookmarks, open_notes = await db.count_word_references(word_id)
    assert (bookmarks, open_notes) == (0, 1)


async def test_bookmark_toggle_and_unknown_word(db) -> None:
    word_id = (await db.search_words("", limit=1))[0]["word_id"]
    assert await db.toggle_bookmark(3, word_id) is True
    assert await db.toggle_bookmark(3, word_id) is False
    with pytest.raises(LookupError):
        await db.toggle_bookmark(3, 999_999)


async def test_delete_by_id_removes_bookmarks_and_hides_notes(db) -> None:
    word_id = (await db.search_words("", limit=1))[0]["word_id"]
    await db.toggle_bookmark(3, word_id)
    await db.record_quiz_wrong(3, word_id)
    assert await db.count_word_references(word_id) == (1, 1)

    before = await db.count_words()
    assert await db.delete_word_by_id(word_id) == 1
    assert await db.count_words() == before - 1
    assert await db.get_word_by_id(word_id) is None
    assert (await db.count_word_references(word_id))[0] == 0  # 단어장 항목도 함께 정리
    assert await db.delete_word_by_id(word_id) == 0           # 두 번째는 지울 것이 없음


async def test_heartbeat_upsert_keeps_single_row(db) -> None:
    assert await db.get_health() is None
    for guilds in (1, 2):
        await db.record_heartbeat(
            started_at="2026-12-19T00:00:00+00:00", version="abc1234",
            admin_count=2, guild_count=guilds, discord_py="2.7.1",
        )
    health = await db.get_health()
    assert health is not None
    assert health["guild_count"] == 2 and health["db_kind"] == "sqlite"
    rows = await db.backend.fetch_all("SELECT COUNT(*) AS cnt FROM bot_health")
    assert rows[0]["cnt"] == 1


async def test_close_twice_is_safe(db) -> None:
    await db.close()
    await db.close()  # 종료 신호 + async with 로 겹쳐 불려도 오류가 없어야 합니다
    assert "연결" in db.pool_status() or db.pool_status()


@pytest.mark.parametrize("new_asyncpg", [True, False], ids=["0.32+", "0.31"])
async def test_pool_opens_one_connection_but_keeps_none_idle(monkeypatch, new_asyncpg: bool) -> None:
    """시작할 때 연결을 확인하되, 쉬는 커넥션은 붙잡아 두지 않습니다. (asyncpg 0.32 에서 min_size 의 뜻이 바뀜)"""
    import asyncpg

    from database import PostgresBackend

    seen: dict = {}

    async def create_pool_new(dsn, *, min_size=10, init_size=None, **kwargs):
        seen.update(min_size=min_size, init_size=init_size)

    async def create_pool_old(dsn, *, min_size=10, **kwargs):
        seen.update(min_size=min_size)

    monkeypatch.setattr(asyncpg, "create_pool", create_pool_new if new_asyncpg else create_pool_old)
    # PC 감시 도구(ops/)가 min_size · max_size 라는 이름으로 부릅니다. 이름을 바꾸면 감시와 백업이 멈춥니다.
    await PostgresBackend("postgresql://u:p@localhost/db", min_size=1, max_size=1).connect()
    assert seen == ({"min_size": 0, "init_size": 1} if new_asyncpg else {"min_size": 1})
