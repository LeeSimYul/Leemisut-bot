"""
알림: PC 경비원 이벤트 로그(출처 PcGuard)에 적으면 기존 phone.ps1 이 휴대폰 · 채널로 보냅니다.

- 높음(high)   = ID 100, Error   → 휴대폰 푸시
- 주의(medium) = ID 101, Warning → 채널에만 쌓임
- 메시지 첫 줄은 제목 '🤖 이미숫 봇: …'(150자 이내), 둘째 줄부터 내용입니다.
- 메시지는 환경 변수로만 PowerShell 에 넘깁니다. 명령줄에 넣지 않으므로 따옴표 등으로 명령을 꾸며 넣을 수 없습니다.
- 기록에 실패하면 logs\\alert-fallback.log 에 남기고 횟수를 셉니다. 다음에 성공할 때 그 횟수를 주의 알림으로 한 번 알립니다.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol

from ops.paths import guard_dir, logs_dir

log = logging.getLogger(__name__)

TITLE_PREFIX = "🤖 이미숫 봇: "
MAX_TITLE = 150
MAX_MESSAGE = 30_000  # 이벤트 로그 한 항목의 한도(31,839자)보다 조금 작게
EVENT_SOURCE = "PcGuard"
EVENT_TYPES: dict[str, tuple[int, str]] = {"high": (100, "Error"), "medium": (101, "Warning")}
ALERT_TEXT_ENV = "KSLGUARD_ALERT_TEXT"
FALLBACK_LOG = "alert-fallback.log"
FAILURE_FILE = "alert-failures.json"
POWERSHELL_TIMEOUT = 30  # 초

# 테스트는 이 둘을 가짜로 바꿉니다 (tests/conftest.py). 진짜 이벤트 로그에 쓰면 휴대폰이 울립니다.
_run = subprocess.run


@dataclass(frozen=True)
class Alert:
    level: Literal["high", "medium"]
    title: str
    detail: str


class AlertSink(Protocol):
    def emit(self, alert: Alert) -> None: ...


def format_event(alert: Alert) -> tuple[int, str, str]:
    """(이벤트 ID, 종류, 메시지). 제목 안의 줄바꿈은 공백으로 바꿔 첫 줄에 둡니다."""
    if alert.level not in EVENT_TYPES:
        raise ValueError(f"알 수 없는 알림 단계: {alert.level!r}")
    event_id, entry_type = EVENT_TYPES[alert.level]
    one_line = alert.title.replace("\r", " ").replace("\n", " ")
    title = (TITLE_PREFIX + one_line)[:MAX_TITLE]
    message = f"{title}\r\n{alert.detail}"[:MAX_MESSAGE]
    return event_id, entry_type, message


def _powershell_command(event_id: int, entry_type: str) -> str:
    # 바뀌는 값은 고정 표(EVENT_TYPES)에서 온 숫자와 단어뿐입니다. 메시지는 $env 로 읽습니다.
    return (
        "try { [Diagnostics.EventLog]::WriteEntry("
        f"'{EVENT_SOURCE}', $env:{ALERT_TEXT_ENV}, "
        f"[Diagnostics.EventLogEntryType]::{entry_type}, {event_id}); exit 0 }} "
        "catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }"
    )


class EventLogSink:
    """Windows 이벤트 로그에 알림을 적습니다. 실패해도 예외를 밖으로 내지 않습니다."""

    def emit(self, alert: Alert) -> None:
        if not self._write(alert):
            self._record_failure(alert)
            return
        self._report_past_failures()

    def _write(self, alert: Alert) -> bool:
        event_id, entry_type, message = format_event(alert)
        env = {**os.environ, ALERT_TEXT_ENV: message}
        args = [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
            _powershell_command(event_id, entry_type),
        ]
        try:
            result = _run(
                args, env=env, capture_output=True, timeout=POWERSHELL_TIMEOUT, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("이벤트 로그 기록 실패 (%s)", type(exc).__name__)
            return False
        if result.returncode != 0:
            stderr = (result.stderr or b"").decode("utf-8", errors="replace").strip()
            log.warning("이벤트 로그 기록 실패 (종료 코드 %s): %s", result.returncode, stderr[:300])
            return False
        return True

    # ── 실패 대비 ────────────────────────────────────────────────
    @staticmethod
    def _failure_file() -> Path:
        return guard_dir() / FAILURE_FILE

    def _read_failures(self) -> int:
        try:
            count = json.loads(self._failure_file().read_text(encoding="utf-8")).get("count", 0)
            return count if isinstance(count, int) and count > 0 else 0
        except (OSError, ValueError, AttributeError):
            return 0

    def _write_failures(self, count: int) -> None:
        path = self._failure_file()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"count": count}), encoding="utf-8")
        except OSError as exc:
            log.error("알림 실패 횟수를 저장하지 못했습니다 (%s)", type(exc).__name__)

    def _record_failure(self, alert: Alert) -> None:
        line = "\t".join((
            datetime.now().astimezone().isoformat(timespec="seconds"),
            alert.level,
            alert.title.replace("\r", " ").replace("\n", " "),
            alert.detail.replace("\r", " ").replace("\n", " / "),
        ))
        try:
            logs_dir().mkdir(parents=True, exist_ok=True)
            with (logs_dir() / FALLBACK_LOG).open("a", encoding="utf-8") as file:
                file.write(line + "\n")
        except OSError as exc:
            log.error("알림 대비 기록도 실패했습니다 (%s)", type(exc).__name__)
        self._write_failures(self._read_failures() + 1)

    def _report_past_failures(self) -> None:
        count = self._read_failures()
        if count == 0:
            return
        notice = Alert(
            "medium",
            f"알림 기록이 {count}번 실패했어요",
            f"놓친 알림은 {logs_dir() / FALLBACK_LOG} 에 있습니다.",
        )
        if self._write(notice):
            self._write_failures(0)
        else:
            self._record_failure(notice)


_sink_factory: Callable[[], AlertSink] = EventLogSink


def default_sink() -> AlertSink:
    """작업들이 쓰는 기본 알림 출구. 테스트에서는 기록만 하는 가짜로 바뀝니다."""
    return _sink_factory()
