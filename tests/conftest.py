"""
공통 준비물. 테스트는 디스코드 · 운영 DB 에 접속하지 않습니다.
DB 가 필요한 테스트는 임시 폴더의 SQLite 파일로 돌립니다. (운영과 같은 Database 코드)
"""
from __future__ import annotations

import asyncio
import logging
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from database import Database  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """개발자 PC 의 .env 값이 테스트에 섞이지 않도록 운영 관련 키를 비웁니다."""
    for key in (
        "DATABASE_URL", "BACKUP_DATABASE_URL", "REQUIRE_DATABASE_URL", "ADMIN_USER_IDS",
        "ALERT_WEBHOOK_URL", "HEALTHCHECK_URL", "BOT_VERSION", "SEED_MOCK_WORDS", "SYNC_COMMANDS",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
async def db(tmp_path: Path):
    """더미 단어 몇 개가 들어 있는 임시 SQLite DB."""
    database = Database(str(tmp_path / "test.db"), seed_mock=True)
    await database.connect()
    try:
        yield database
    finally:
        await database.close()


# ── 집 PC 감시 · 백업 도구(ops/) ──────────────────────────────────
SEED_USER_IDS = (101, 102)
SEED_SENTENCES = (
    (1, "일상회화", "안녕하세요", "안녕", "", 1, "", [1]),
    (2, "VRChat", "한국수어 · 🤟 반가워요", "반갑다", "고개를 끄덕여요", 2, "테스트", [1, 2]),
)


class FakeAlertSink:
    """기록만 하는 가짜 알림 출구. 보낸 알림은 .alerts 에 쌓입니다."""

    def __init__(self) -> None:
        self.alerts: list[Any] = []

    def emit(self, alert: Any) -> None:
        self.alerts.append(alert)


def _forbid_event_log(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("테스트에서 진짜 이벤트 로그 쓰기 금지 (높음 알림은 휴대폰을 울립니다)")


@pytest.fixture(autouse=True)
def fake_alert_sink(monkeypatch: pytest.MonkeyPatch) -> FakeAlertSink:
    """기본 알림 출구를 가짜로 바꾸고, 진짜 이벤트 로그에 쓰는 길도 막습니다."""
    from ops import alerts

    sink = FakeAlertSink()
    monkeypatch.setattr(alerts, "_sink_factory", lambda: sink)
    monkeypatch.setattr(alerts, "_run", _forbid_event_log)
    return sink


@pytest.fixture(autouse=True)
def ops_dirs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """감시 · 백업 폴더를 임시 폴더로 돌리고, 진짜 읽기 계정 주소를 지웁니다. 붙은 기록 파일은 닫습니다."""
    monkeypatch.setenv("KSLGUARD_DIR", str(tmp_path / "kslguard"))
    monkeypatch.setenv("KSLGUARD_BACKUP_ROOT", str(tmp_path / "backups"))
    monkeypatch.delenv("KSLGUARD_READER_DSN", raising=False)
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield tmp_path
    for handler in [h for h in root.handlers if h not in handlers]:
        root.removeHandler(handler)
        handler.close()
    root.setLevel(level)


@pytest.fixture
def run() -> Iterator[Callable[..., Any]]:
    """run(코루틴) - 동기 테스트에서 비동기 코드를 끝까지 실행하고 결과를 돌려줍니다."""
    loop = asyncio.new_event_loop()
    yield loop.run_until_complete
    loop.close()


@pytest.fixture
def seeded_db(tmp_path: Path, run: Callable[..., Any]) -> Iterator[Database]:
    """단어 4개 · 유저 2명 · 문장 2개가 들어 있는 임시 SQLite DB."""
    database = Database(tmp_path / "seeded.db", dsn="", seed_mock=True)
    run(database.connect())
    for user_id in SEED_USER_IDS:
        run(database.add_reward(user_id, 10, 5))
    run(database.sync_sentences(SEED_SENTENCES))
    yield database
    run(database.close())
