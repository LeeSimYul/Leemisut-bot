"""
공통 준비물. 테스트는 디스코드 · 운영 DB 에 접속하지 않습니다.
DB 가 필요한 테스트는 임시 폴더의 SQLite 파일로 돌립니다. (운영과 같은 Database 코드)
"""
from __future__ import annotations

import sys
from pathlib import Path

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
