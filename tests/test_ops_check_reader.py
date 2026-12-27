"""ops/check_reader.py - 읽기 전용 계정이 표 12개를 읽고, 쓰기는 거부되는지 점검."""
from __future__ import annotations

from typing import Any, Sequence

import pytest

from ops import check_reader as module
from ops.check_reader import READER_TABLES, ReaderCheck, check_reader, reader_ok


class SqlStateError(Exception):
    """asyncpg 예외처럼 sqlstate 를 가진 가짜 오류."""

    def __init__(self, sqlstate: str) -> None:
        super().__init__(f"sqlstate {sqlstate}")
        self.sqlstate = sqlstate


class WrappedBackend:
    """seeded SQLite 백엔드를 감싸 쓰기·읽기 실패를 흉내 냅니다."""

    def __init__(self, inner: Any, *, write_error: Exception | None = None,
                 read_error: Exception | None = None) -> None:
        self.inner = inner
        self.dialect = inner.dialect
        self.write_error = write_error
        self.read_error = read_error
        self.closed = False

    async def connect(self) -> None:
        return None

    async def close(self) -> None:
        self.closed = True

    async def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> Any:
        if self.read_error is not None:
            raise self.read_error
        return await self.inner.fetch_one(sql, params)

    async def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        if self.write_error is not None:
            raise self.write_error
        return await self.inner.execute(sql, params)

    def transaction(self) -> Any:
        return self.inner.transaction()


ALL_COUNTS = {name: 0 for name in READER_TABLES}


def test_reader_tables_are_the_twelve_backup_tables() -> None:
    assert len(READER_TABLES) == 12
    assert set(READER_TABLES) == {
        "users", "sign_words", "sign_sentences", "quiz_logs", "user_bookmarks",
        "user_quiz_notes", "sentence_submissions", "lessons", "lesson_reviews", "lesson_answers",
        "deletion_requests", "bot_health",
    }


def test_reader_ok_rules() -> None:
    assert reader_ok(ReaderCheck(dict(ALL_COUNTS), True, None)) is True

    all_but_last = {name: 0 for name in READER_TABLES[:-1]}
    assert reader_ok(ReaderCheck(all_but_last, True, None)) is False
    assert reader_ok(ReaderCheck(dict(ALL_COUNTS), False, None)) is False
    assert reader_ok(ReaderCheck(dict(ALL_COUNTS), True, "boom")) is False


def test_counts_tables_and_undoes_allowed_write(seeded_db: Any, run: Any) -> None:
    check = run(check_reader(seeded_db.backend))

    assert check.error is None
    assert check.row_counts["sign_words"] == 4
    assert check.row_counts["users"] == 2
    assert check.row_counts["sign_sentences"] == 2
    assert check.row_counts["bot_health"] == 0
    assert check.write_rejected is False  # SQLite 는 쓰기를 막지 않습니다
    assert reader_ok(check) is False
    assert run(seeded_db.get_health()) is None  # 시험 쓰기는 되돌려졌음


@pytest.mark.parametrize("sqlstate", ["25006", "42501"])
def test_rejected_write_detected(seeded_db: Any, run: Any, sqlstate: str) -> None:
    backend = WrappedBackend(seeded_db.backend, write_error=SqlStateError(sqlstate))
    check = run(check_reader(backend))
    assert check.write_rejected is True
    assert reader_ok(check) is True


def test_unexpected_write_error_reported(seeded_db: Any, run: Any) -> None:
    backend = WrappedBackend(seeded_db.backend, write_error=SqlStateError("23505"))
    check = run(check_reader(backend))
    assert check.write_rejected is False
    assert check.error is not None and "SqlStateError" in check.error
    assert reader_ok(check) is False


def test_read_failure_reported(seeded_db: Any, run: Any) -> None:
    backend = WrappedBackend(seeded_db.backend, read_error=OSError("network down"))
    check = run(check_reader(backend))
    assert check.error is not None and "OSError" in check.error
    assert reader_ok(check) is False


def test_main_without_secret_explains(capsys: pytest.CaptureFixture[str]) -> None:
    assert module.main() == 1
    assert "install.ps1" in capsys.readouterr().out


def test_main_prints_counts_only(seeded_db: Any, run: Any, monkeypatch: pytest.MonkeyPatch,
                                 capsys: pytest.CaptureFixture[str]) -> None:
    made: list[tuple[str, dict]] = []
    backend = WrappedBackend(seeded_db.backend, write_error=SqlStateError("25006"))

    def fake_backend(dsn: str, **kwargs: Any) -> WrappedBackend:
        made.append((dsn, kwargs))
        return backend

    fake_dsn = "postgresql://reader:pw-not-printed@localhost/db"
    monkeypatch.setattr(module, "load_reader_dsn", lambda: fake_dsn)
    monkeypatch.setattr(module, "PostgresBackend", fake_backend)

    assert run(module.main_async()) == 0

    out = capsys.readouterr().out
    assert made == [(fake_dsn, {"min_size": 1, "max_size": 1})]
    assert "pw-not-printed" not in out
    assert "sign_words: 4" in out
    assert "감사합니다" not in out  # 단어 값은 출력하지 않음 (MOCK_SIGN_WORDS 의 단어)
    assert backend.closed is True


def test_main_reports_problem(seeded_db: Any, run: Any, monkeypatch: pytest.MonkeyPatch,
                              capsys: pytest.CaptureFixture[str]) -> None:
    backend = WrappedBackend(seeded_db.backend)  # 쓰기가 막히지 않음 = 잘못된 설정
    monkeypatch.setenv("KSLGUARD_READER_DSN", "postgresql://x")
    monkeypatch.setattr(module, "PostgresBackend", lambda dsn, **kw: backend)

    assert run(module.main_async()) == 1
    assert "확인" in capsys.readouterr().out
