"""
예약 작업의 입구. 작업 폴더가 어디든 같은 방식으로 돌아갑니다.

    python ops\\run_job.py <backup|watch|drill|check-reader|alert-test> [--guard-dir 폴더] [--backup-root 폴더]

종료 코드: 0 성공, 1 실패, 2 잘못된 작업 이름
"""
from __future__ import annotations

import importlib
import logging
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    # 'python ops\run_job.py' 로 부르면 sys.path[0] 이 ops 폴더입니다. 저장소 루트로 바꿔 둡니다.
    sys.path[0] = str(REPO_ROOT)

from ops.alerts import Alert, default_sink  # noqa: E402
from ops.paths import BACKUP_ROOT_ENV, GUARD_DIR_ENV, setup_job_logging  # noqa: E402

log = logging.getLogger("ops.run_job")

JOB_MODULES: dict[str, str] = {
    "backup": "ops.backup",
    "watch": "ops.watch",
    "drill": "ops.restore_drill",
    "check-reader": "ops.check_reader",
}
ALERT_TEST = "alert-test"
FOLDER_OPTIONS = {"--guard-dir": GUARD_DIR_ENV, "--backup-root": BACKUP_ROOT_ENV}
USAGE = ("사용법: python ops\\run_job.py <" + "|".join([*JOB_MODULES, ALERT_TEST]) + ">"
         " [--guard-dir 폴더] [--backup-root 폴더]")


def send_test_alert() -> int:
    """주의 알림 하나만 보냅니다. 휴대폰 푸시는 없고 채널에만 쌓입니다."""
    default_sink().emit(Alert("medium", "알림 시험", "KslGuard 알림이 PC 경비원 채널까지 오는지 확인하는 시험입니다."))
    return 0


def run(job: str) -> int:
    setup_job_logging(job)
    if job == ALERT_TEST:
        return send_test_alert()
    try:
        module = importlib.import_module(JOB_MODULES[job])
        return int(module.main())
    except Exception:  # 작업이 뜻밖에 죽어도 기록은 남깁니다 (감시가 백업 공백을 따로 알립니다)
        log.exception("작업 %s 이(가) 예기치 않게 멈췄습니다", job)
        return 1


def _parse(args: list[str]) -> tuple[str, dict[str, str]] | None:
    """<작업> [--guard-dir 폴더] [--backup-root 폴더] → (작업, {환경 변수: 값}). 잘못되면 None."""
    if not args or (args[0] not in JOB_MODULES and args[0] != ALERT_TEST):
        return None
    overrides: dict[str, str] = {}
    rest = args[1:]
    while rest:
        if len(rest) < 2 or rest[0] not in FOLDER_OPTIONS:
            return None
        overrides[FOLDER_OPTIONS[rest[0]]] = rest[1]
        rest = rest[2:]
    return args[0], overrides


def main(argv: list[str] | None = None) -> int:
    parsed = _parse(sys.argv[1:] if argv is None else argv)
    if parsed is None:
        print(USAGE)
        return 2
    job, overrides = parsed
    # 설치 때 기본이 아닌 폴더를 고르면 예약 작업이 이 옵션으로 넘겨 줍니다
    os.environ.update(overrides)
    return run(job)


if __name__ == "__main__":
    sys.exit(main())
