"""감시자가 쓰는 폴더 위치와 작업별 기록 파일. 환경 변수로 바꿀 수 있습니다 (테스트 · 다른 PC)."""
from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

GUARD_DIR_ENV = "KSLGUARD_DIR"
BACKUP_ROOT_ENV = "KSLGUARD_BACKUP_ROOT"
DEFAULT_GUARD_DIR = Path(r"C:\ProgramData\KslGuard")
DEFAULT_BACKUP_ROOT = Path(r"E:\KSL-Backups\leemisut-db")

LOG_MAX_BYTES = 1_000_000  # 작업 기록 파일 하나 1MB
LOG_BACKUP_COUNT = 3       # 지난 기록 3개까지 보관
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name, "").strip()
    return Path(value) if value else default


def guard_dir() -> Path:
    """설치 · 기록 · 비밀 폴더. 기본 C:\\ProgramData\\KslGuard"""
    return _env_path(GUARD_DIR_ENV, DEFAULT_GUARD_DIR)


def backup_root() -> Path:
    """백업 폴더. 기본 E:\\KSL-Backups\\leemisut-db"""
    return _env_path(BACKUP_ROOT_ENV, DEFAULT_BACKUP_ROOT)


def logs_dir() -> Path:
    return guard_dir() / "logs"


def setup_job_logging(job: str) -> None:
    """logs\\{job}.log 에 기록을 남깁니다 (1MB × 3). 같은 파일로 두 번 불러도 핸들러는 하나입니다."""
    directory = logs_dir()
    directory.mkdir(parents=True, exist_ok=True)
    target = str((directory / f"{job}.log").resolve())

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for handler in root.handlers:
        if isinstance(handler, RotatingFileHandler) and handler.baseFilename == target:
            return

    handler = RotatingFileHandler(
        target, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root.addHandler(handler)
