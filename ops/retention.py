"""
백업 보관 정리: 일간 30개, 월간 12개.

- 이름이 leemisut-YYMMDD.sqlite 인 파일과 그 짝 manifest 만 다룹니다. 다른 파일은 절대 지우지 않습니다.
- 가장 최근 달의 월간 파일이 없으면, 그 달의 가장 이른 일간 파일을 월간 폴더로 복사합니다.
  (1일 백업을 놓친 달도 월간 파일이 생깁니다)
"""
from __future__ import annotations

import logging
import re
import shutil
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

NAME_PATTERN = re.compile(r"^leemisut-(\d{6})\.sqlite$")
DAILY_DIR = "daily"
MONTHLY_DIR = "monthly"


@dataclass(frozen=True)
class RetentionPlan:
    delete_daily: tuple[str, ...]
    promote_to_monthly: str | None
    delete_monthly: tuple[str, ...]


def manifest_name(db_name: str) -> str:
    """leemisut-261213.sqlite → leemisut-261213.manifest.json"""
    return db_name.removesuffix(".sqlite") + ".manifest.json"


def _backups(names: Sequence[str]) -> list[str]:
    """이름 규칙에 맞는 백업 파일만, 오래된 것부터. (YYMMDD 는 글자 순서 = 날짜 순서)"""
    return sorted(name for name in names if NAME_PATTERN.match(name))


def _month(db_name: str) -> str:
    match = NAME_PATTERN.match(db_name)
    if match is None:
        raise ValueError(f"백업 파일 이름이 아닙니다: {db_name}")
    return match.group(1)[:4]  # YYMM


def _with_manifests(db_names: Sequence[str], present: Sequence[str]) -> tuple[str, ...]:
    existing = set(present)
    result: list[str] = []
    for name in db_names:
        result.append(name)
        if manifest_name(name) in existing:
            result.append(manifest_name(name))
    return tuple(result)


def _oldest_beyond(names: list[str], keep: int) -> list[str]:
    return names[:-keep] if len(names) > keep else []


def plan_retention(
    daily: Sequence[str],
    monthly: Sequence[str],
    *,
    keep_daily: int = 30,
    keep_monthly: int = 12,
) -> RetentionPlan:
    daily_db = _backups(daily)
    monthly_db = _backups(monthly)

    promote: str | None = None
    if daily_db:
        newest_month = _month(daily_db[-1])
        if not any(_month(name) == newest_month for name in monthly_db):
            promote = next(name for name in daily_db if _month(name) == newest_month)

    monthly_after = sorted(monthly_db + ([promote] if promote else []))
    return RetentionPlan(
        delete_daily=_with_manifests(_oldest_beyond(daily_db, keep_daily), daily),
        promote_to_monthly=promote,
        delete_monthly=_with_manifests(_oldest_beyond(monthly_after, keep_monthly), monthly),
    )


def list_names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir() if path.is_file())


def apply_retention(root: Path, plan: RetentionPlan) -> None:
    """승격(복사)을 먼저 하고, 그다음 지웁니다."""
    daily, monthly = root / DAILY_DIR, root / MONTHLY_DIR
    if plan.promote_to_monthly:
        monthly.mkdir(parents=True, exist_ok=True)
        for name in (plan.promote_to_monthly, manifest_name(plan.promote_to_monthly)):
            if (daily / name).is_file():
                shutil.copy2(daily / name, monthly / name)
        log.info("월간 백업으로 승격: %s", plan.promote_to_monthly)
    for folder, names in ((daily, plan.delete_daily), (monthly, plan.delete_monthly)):
        for name in names:
            (folder / name).unlink(missing_ok=True)
            log.info("오래된 백업 삭제: %s\\%s", folder.name, name)
