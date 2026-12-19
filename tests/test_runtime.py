"""utils/runtime.py - 운영 안전장치 도우미"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from utils import runtime
from utils.runtime import (
    HEARTBEAT_STALE_SECONDS,
    clip_alert,
    database_config_error,
    env_flag,
    format_duration,
    heartbeat_is_stale,
    read_git_version,
    seconds_since,
)


@pytest.mark.parametrize("raw, expected", [
    ("1", True), ("true", True), (" YES ", True), ("on", True),
    ("0", False), ("false", False), ("off", False), ("no", False),
])
def test_env_flag_words(raw: str, expected: bool) -> None:
    assert env_flag("X", env={"X": raw}) is expected


def test_env_flag_default_for_empty_or_typo() -> None:
    assert env_flag("X", default=True, env={}) is True
    assert env_flag("X", default=False, env={"X": "ture"}) is False  # 오타는 기본값


def test_database_required_but_missing() -> None:
    assert database_config_error({"REQUIRE_DATABASE_URL": "1"}) is not None
    assert database_config_error({"REQUIRE_DATABASE_URL": "1", "DATABASE_URL": "postgresql://x"}) is None
    assert database_config_error({}) is None  # 기본은 강제하지 않음 (로컬 개발)


def _fake_repo(tmp_path: Path, head: str, refs: dict[str, str] | None = None, packed: str = "") -> Path:
    git = tmp_path / ".git"
    git.mkdir()
    (git / "HEAD").write_text(head + "\n")
    for ref, sha in (refs or {}).items():
        path = git / ref
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(sha + "\n")
    if packed:
        (git / "packed-refs").write_text(packed)
    return tmp_path


def test_git_version_from_branch_ref(tmp_path: Path) -> None:
    repo = _fake_repo(tmp_path, "ref: refs/heads/main", {"refs/heads/main": "ebcb831aaaabbbb"})
    assert read_git_version(repo, env={}) == "ebcb831"


def test_git_version_detached_head(tmp_path: Path) -> None:
    repo = _fake_repo(tmp_path, "1234567890abcdef")
    assert read_git_version(repo, env={}) == "1234567"


def test_git_version_packed_refs(tmp_path: Path) -> None:
    repo = _fake_repo(
        tmp_path, "ref: refs/heads/main",
        packed="# pack-refs with: peeled\nabcdef0123456 refs/heads/main\n",
    )
    assert read_git_version(repo, env={}) == "abcdef0"


def test_git_version_fallback(tmp_path: Path) -> None:
    assert read_git_version(tmp_path, env={"BOT_VERSION": "v4"}) == "v4"
    assert read_git_version(tmp_path, env={}) == "unknown"


def test_clip_alert_limits_length() -> None:
    assert clip_alert("가" * 5000).endswith("…")
    assert len(clip_alert("가" * 5000)) == runtime.ALERT_MAX_LENGTH


def test_duration_and_staleness() -> None:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
    assert seconds_since("2026-12-19T11:58:00+00:00", now) == 120
    assert seconds_since("2026-12-19T11:58:00", now) == 120  # 시간대 없으면 UTC
    assert seconds_since("엉터리", now) is None
    assert format_duration(90061) == "1일 1시간"
    assert format_duration(65) == "1분 5초"
    assert format_duration(0) == "0초"
    assert heartbeat_is_stale(None) is True
    assert heartbeat_is_stale(60) is False
    assert heartbeat_is_stale(HEARTBEAT_STALE_SECONDS + 1) is True


async def test_alert_and_ping_skip_without_url() -> None:
    assert await runtime.send_alert("hi", url="") is False
    assert await runtime.ping_healthcheck(url="") is False
