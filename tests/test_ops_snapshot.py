"""ops/snapshot.py · ops/tables.py - 표 12개를 SQLite 파일로 뜨고, 다시 읽어 행 수와 해시로 검증."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import pytest

from ops import snapshot
from ops.snapshot import normalize_value, table_digest, take_snapshot
from ops.tables import BOT_HEALTH_SPEC, ORDER_BY, backup_specs

KST = timezone(timedelta(hours=9))


def read_rows(path: Path, sql: str) -> list[tuple]:
    conn = sqlite3.connect(path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def heartbeat(db: Any, run: Any) -> None:
    started = datetime(2026, 12, 12, 3, 0, tzinfo=timezone.utc)
    run(db.record_heartbeat(started_at=started.isoformat(), version="abc1234", admin_count=1,
                            guild_count=1, discord_py="2.7.1"))


def test_backup_specs_cover_twelve_tables() -> None:
    names = [spec.name for spec in backup_specs()]
    assert len(names) == 12
    assert names[-1] == "bot_health"
    assert set(names) == set(ORDER_BY)
    assert BOT_HEALTH_SPEC.columns[0] == "id"


def test_snapshot_roundtrip(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    heartbeat(seeded_db, run)
    dest = tmp_path / "daily" / "leemisut-261213.sqlite"

    result = run(take_snapshot(seeded_db.backend, dest))

    assert result.ok and result.mismatches == ()
    assert set(result.tables) == {spec.name for spec in backup_specs()}
    assert result.tables["sign_words"].rows == 4
    assert result.tables["users"].rows == 2
    assert result.tables["sign_sentences"].rows == 2
    assert result.tables["bot_health"].rows == 1
    assert result.tables["quiz_logs"].rows == 0
    assert dest.is_file()
    assert not dest.with_suffix(".partial").exists()
    assert read_rows(dest, "SELECT count(*) FROM sign_words") == [(4,)]
    # NULL 은 NULL 그대로 (빈 글자로 바뀌지 않음)
    assert read_rows(dest, "SELECT last_quiz_date FROM users ORDER BY user_id") == [(None,), (None,)]
    # 백업 파일은 WAL 없이 파일 하나로 끝남
    assert read_rows(dest, "PRAGMA journal_mode") == [("delete",)]


def test_digest_distinguishes_null_and_empty() -> None:
    assert table_digest([(None,)]) != table_digest([("",)])


def test_digest_depends_on_row_boundaries() -> None:
    assert table_digest([("a", "b")]) != table_digest([("a",), ("b",)])
    assert table_digest([]) == table_digest([])


def test_korean_text_preserved(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    dest = tmp_path / "k.sqlite"
    run(take_snapshot(seeded_db.backend, dest))
    rows = read_rows(dest, "SELECT korean_text FROM sign_sentences WHERE id = 2")
    assert rows == [("한국수어 · 🤟 반가워요",)]


def test_normalize_aware_datetime() -> None:
    value = datetime(2026, 12, 12, 12, 0, tzinfo=KST)
    assert normalize_value(value) == "2026-12-12T03:00:00+00:00"


def test_normalize_naive_rejected() -> None:
    with pytest.raises(ValueError):
        normalize_value(datetime(2026, 12, 12, 12, 0))


def test_normalize_other_values_unchanged() -> None:
    assert normalize_value(None) is None
    assert normalize_value("") == ""
    assert normalize_value(7) == 7


class DatetimeSource:
    """Postgres 처럼 TIMESTAMPTZ 를 datetime 으로 돌려주는 가짜 원본."""

    dialect = "postgres"

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[tuple]:
        assert "ORDER BY id" in sql
        when = datetime(2026, 12, 12, 12, 0, tzinfo=KST)
        return [(1, when, when, "v", "postgres", 1, 1, "2.7.1")]


def test_fetch_table_normalizes(run: Any) -> None:
    rows = run(snapshot.fetch_table(DatetimeSource(), BOT_HEALTH_SPEC))
    assert rows == [(1, "2026-12-12T03:00:00+00:00", "2026-12-12T03:00:00+00:00",
                     "v", "postgres", 1, 1, "2.7.1")]


def test_mismatch_detected(seeded_db: Any, run: Any, tmp_path: Path,
                           monkeypatch: pytest.MonkeyPatch) -> None:
    original = snapshot._write_partial

    async def tampering(source: Any, partial: Path) -> Any:
        expected = await original(source, partial)
        conn = sqlite3.connect(partial)
        try:
            conn.execute("UPDATE sign_words SET meaning = meaning || '!' WHERE word_id = 1")
            conn.commit()
        finally:
            conn.close()
        return expected

    monkeypatch.setattr(snapshot, "_write_partial", tampering)
    dest = tmp_path / "m.sqlite"

    result = run(take_snapshot(seeded_db.backend, dest))

    assert not result.ok
    assert result.mismatches == ("sign_words",)
    assert not dest.exists()
    assert not dest.with_suffix(".partial").exists()


def test_source_failure_leaves_no_partial(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    class BrokenSource:
        dialect = "postgres"

        async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[tuple]:
            raise OSError("network down")

    dest = tmp_path / "b.sqlite"
    with pytest.raises(OSError):
        run(take_snapshot(BrokenSource(), dest))
    assert not dest.exists()
    assert not dest.with_suffix(".partial").exists()


def test_rerun_same_day_replaces(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    dest = tmp_path / "leemisut-261213.sqlite"
    first = run(take_snapshot(seeded_db.backend, dest))
    run(seeded_db.add_reward(103, 1, 1))

    second = run(take_snapshot(seeded_db.backend, dest))

    assert first.tables["users"].rows == 2
    assert second.ok and second.tables["users"].rows == 3
    assert read_rows(dest, "SELECT count(*) FROM users") == [(3,)]
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.startswith("leemisut")) == [dest.name]


def test_stale_partial_is_replaced(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    dest = tmp_path / "s.sqlite"
    dest.with_suffix(".partial").write_bytes(b"garbage from a crashed run")
    assert run(take_snapshot(seeded_db.backend, dest)).ok
    assert not dest.with_suffix(".partial").exists()


def test_destination_never_uses_database_url(seeded_db: Any, run: Any, tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    # 환경에 운영 DB 주소가 있어도 백업 파일은 SQLite 로만 씁니다 (asyncpg 접속은 conftest 가 막음)
    monkeypatch.setenv("DATABASE_URL", "postgresql://prod.example.invalid/db")
    assert run(take_snapshot(seeded_db.backend, tmp_path / "u.sqlite")).ok
