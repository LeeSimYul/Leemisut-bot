"""ops/secret_store.py · ops/paths.py - 읽기 계정 주소 보관(DPAPI)과 경로."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

from ops import paths
from ops.secret_store import (
    READER_DSN_ENV,
    ReaderSecretMissing,
    load_reader_dsn,
    protect_for_tests,
    secret_path,
)

FAKE_DSN = "postgresql://reader:pw@localhost/db"


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(READER_DSN_ENV, FAKE_DSN)
    assert load_reader_dsn() == FAKE_DSN


def test_missing_secret() -> None:
    with pytest.raises(ReaderSecretMissing) as info:
        load_reader_dsn()
    assert "install.ps1" in str(info.value)


def test_secret_path_under_guard_dir() -> None:
    assert secret_path() == paths.guard_dir() / "secret" / "reader-dsn.bin"


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI 는 Windows 전용")
def test_dpapi_roundtrip() -> None:
    blob = protect_for_tests(FAKE_DSN.encode("utf-8"))
    assert FAKE_DSN.encode("utf-8") not in blob  # 평문이 그대로 남지 않음
    secret_path().parent.mkdir(parents=True)
    secret_path().write_bytes(blob)

    assert load_reader_dsn() == FAKE_DSN


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI 는 Windows 전용")
def test_corrupt_secret_explains_fix() -> None:
    secret_path().parent.mkdir(parents=True)
    secret_path().write_bytes(b"not a dpapi blob")

    with pytest.raises(ReaderSecretMissing) as info:
        load_reader_dsn()
    assert "install.ps1" in str(info.value)


def test_paths_follow_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(paths.GUARD_DIR_ENV, str(tmp_path / "g"))
    monkeypatch.setenv(paths.BACKUP_ROOT_ENV, str(tmp_path / "b"))
    assert paths.guard_dir() == tmp_path / "g"
    assert paths.backup_root() == tmp_path / "b"


def test_paths_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(paths.GUARD_DIR_ENV)
    monkeypatch.delenv(paths.BACKUP_ROOT_ENV)
    assert paths.guard_dir() == Path(r"C:\ProgramData\KslGuard")
    assert paths.backup_root() == Path(r"E:\KSL-Backups\leemisut-db")


def test_setup_job_logging_writes_file() -> None:
    root = logging.getLogger()
    before = list(root.handlers)
    level = root.level
    try:
        paths.setup_job_logging("watch")
        paths.setup_job_logging("watch")  # 두 번 불러도 핸들러는 하나
        logging.getLogger("ops.test").warning("기록 시험")
        added = [h for h in root.handlers if h not in before]
        assert len(added) == 1
        added[0].flush()
        text = (paths.guard_dir() / "logs" / "watch.log").read_text(encoding="utf-8")
        assert "기록 시험" in text
    finally:
        for handler in [h for h in root.handlers if h not in before]:
            root.removeHandler(handler)
            handler.close()
        root.setLevel(level)
