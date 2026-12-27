"""ops/alerts.py - 이벤트 로그 알림 형식, 명령줄 주입 방지, 실패 대비 기록."""
from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest

from ops import alerts
from ops.alerts import MAX_TITLE, Alert, EventLogSink, format_event
from ops.paths import guard_dir


class FakeRun:
    """subprocess.run 대신 불립니다. results 순서대로 성공(True)·실패(False)를 흉내 냅니다."""

    def __init__(self, results: list[bool]) -> None:
        self.results = list(results)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, args: list[str], **kwargs: Any) -> subprocess.CompletedProcess:
        self.calls.append({"args": args, **kwargs})
        ok = self.results.pop(0) if self.results else True
        return subprocess.CompletedProcess(args, 0 if ok else 1, b"", b"" if ok else b"boom")

    def texts(self) -> list[str]:
        return [call["env"][alerts.ALERT_TEXT_ENV] for call in self.calls]


def test_format_high() -> None:
    event_id, entry_type, message = format_event(Alert("high", "소식이 끊겼어요", "x"))
    assert (event_id, entry_type) == (100, "Error")
    assert message == "🤖 이미숫 봇: 소식이 끊겼어요\r\nx"


def test_format_medium() -> None:
    assert format_event(Alert("medium", "백업 실패", ""))[0:2] == (101, "Warning")


def test_unknown_level_rejected() -> None:
    with pytest.raises(ValueError):
        format_event(Alert("low", "?", ""))  # type: ignore[arg-type]


def test_title_truncated() -> None:
    message = format_event(Alert("medium", "가" * 300, "내용"))[2]
    first_line = message.split("\r\n", 1)[0]
    assert len(first_line) <= MAX_TITLE
    assert first_line.startswith(alerts.TITLE_PREFIX)


def test_title_newlines_stay_on_first_line() -> None:
    message = format_event(Alert("medium", "한 줄\r\n둘째 줄", "내용"))[2]
    assert message.split("\r\n") == ["🤖 이미숫 봇: 한 줄  둘째 줄", "내용"]


def test_message_not_on_command_line(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeRun([True])
    monkeypatch.setattr(alerts, "_run", fake)
    secret_text = "'; Remove-Item C:\\ -Recurse; '"

    EventLogSink().emit(Alert("high", secret_text, "내용"))

    call = fake.calls[0]
    assert all(secret_text not in arg for arg in call["args"])
    assert secret_text in call["env"][alerts.ALERT_TEXT_ENV]
    assert call["args"][0].lower().endswith("powershell.exe")
    assert "-NoProfile" in call["args"] and "-NonInteractive" in call["args"]
    command = call["args"][-1]
    assert "'PcGuard'" in command and "100" in command and "Error" in command


def test_sink_failure_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(alerts, "_run", FakeRun([False]))

    EventLogSink().emit(Alert("high", "소식이 끊겼어요", "x"))  # 예외 없음

    lines = (guard_dir() / "logs" / "alert-fallback.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert "소식이 끊겼어요" in lines[0]
    assert json.loads((guard_dir() / "alert-failures.json").read_text())["count"] == 1


def test_powershell_missing_falls_back(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("powershell.exe")

    monkeypatch.setattr(alerts, "_run", missing)
    EventLogSink().emit(Alert("medium", "백업 실패", "x"))
    assert (guard_dir() / "logs" / "alert-fallback.log").exists()


def test_failure_count_reported_on_next_success(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeRun([False, False, True, True])
    monkeypatch.setattr(alerts, "_run", fake)
    sink = EventLogSink()

    sink.emit(Alert("high", "첫째", ""))
    sink.emit(Alert("high", "둘째", ""))
    sink.emit(Alert("high", "셋째", ""))

    texts = fake.texts()
    assert len(texts) == 4
    assert texts[2].startswith("🤖 이미숫 봇: 셋째")
    assert texts[3].startswith("🤖 이미숫 봇: 알림 기록이 2번 실패했어요")
    assert "101" in fake.calls[3]["args"][-1]  # 주의(휴대폰 푸시 없음)
    assert json.loads((guard_dir() / "alert-failures.json").read_text())["count"] == 0


def test_no_extra_alert_without_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeRun([True])
    monkeypatch.setattr(alerts, "_run", fake)
    EventLogSink().emit(Alert("medium", "알림 시험", ""))
    assert len(fake.calls) == 1


def test_corrupt_failure_file_counts_from_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    guard_dir().mkdir(parents=True, exist_ok=True)
    (guard_dir() / "alert-failures.json").write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(alerts, "_run", FakeRun([False]))
    EventLogSink().emit(Alert("medium", "x", ""))
    assert json.loads((guard_dir() / "alert-failures.json").read_text())["count"] == 1


def test_default_sink_is_fake_in_tests(fake_alert_sink: Any) -> None:
    alerts.default_sink().emit(Alert("medium", "알림 시험", ""))
    assert [a.title for a in fake_alert_sink.alerts] == ["알림 시험"]


def test_real_event_log_blocked_in_tests() -> None:
    with pytest.raises(AssertionError):
        EventLogSink().emit(Alert("high", "울리면 안 됨", ""))
