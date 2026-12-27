"""ops/backup.py - 매일 백업: 스냅샷 + manifest + 보관 정리 + 데이터 점검 알림."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import pytest

from database import KST
from ops import backup as module
from ops.backup import run_backup
from ops.paths import backup_root

TODAY = datetime.now(KST).date()
NAME = f"leemisut-{TODAY:%y%m%d}"


class FakeAlertSink:
    """기록만 하는 알림 출구 (conftest 의 fake_alert_sink 와 같은 모양)."""

    def __init__(self) -> None:
        self.alerts: list[Any] = []

    def emit(self, alert: Any) -> None:
        self.alerts.append(alert)


class DownSource:
    dialect = "postgres"

    async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[tuple]:
        raise OSError("network down")


def test_backup_success(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    started = datetime(2026, 12, 12, 3, 0, tzinfo=timezone.utc)
    run(seeded_db.record_heartbeat(started_at=started.isoformat(), version="abc1234", admin_count=1,
                                   guild_count=1, discord_py="2.7.1"))
    sink = FakeAlertSink()

    outcome = run(run_backup(seeded_db.backend, root=tmp_path, today=TODAY, sink=sink))

    assert outcome.ok and outcome.error is None and outcome.findings == ()
    assert outcome.path == tmp_path / "daily" / f"{NAME}.sqlite"
    assert outcome.path.is_file()
    manifest = json.loads((tmp_path / "daily" / f"{NAME}.manifest.json").read_text(encoding="utf-8"))
    assert set(manifest) >= {"created_at", "bot_version", "seconds", "tables", "missing_images",
                             "findings"}
    assert len(manifest["tables"]) == 12
    assert manifest["tables"]["sign_words"]["rows"] == 4
    assert len(manifest["tables"]["sign_words"]["sha256"]) == 64
    assert manifest["bot_version"] == "abc1234"
    assert manifest["missing_images"] == 4
    assert manifest["findings"] == []
    assert sink.alerts == []
    # 처음 실행: 이번 달 월간 파일로 승격
    assert (tmp_path / "monthly" / f"{NAME}.sqlite").is_file()


def test_bot_version_unknown_without_heartbeat(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    run(run_backup(seeded_db.backend, root=tmp_path, today=TODAY, sink=FakeAlertSink()))
    manifest = json.loads((tmp_path / "daily" / f"{NAME}.manifest.json").read_text(encoding="utf-8"))
    assert manifest["bot_version"] == "unknown"


def test_backup_source_down(run: Any, tmp_path: Path) -> None:
    sink = FakeAlertSink()

    outcome = run(run_backup(DownSource(), root=tmp_path, today=TODAY, sink=sink))

    assert not outcome.ok and outcome.path is None
    assert outcome.error is not None and "OSError" in outcome.error
    assert [(a.level, a.title) for a in sink.alerts] == [("medium", "백업 실패")]
    assert list((tmp_path / "daily").glob("*.partial")) == []
    assert list((tmp_path / "daily").glob("*.sqlite")) == []


def test_backup_mismatch_alerts(seeded_db: Any, run: Any, tmp_path: Path,
                                monkeypatch: pytest.MonkeyPatch) -> None:
    from ops.snapshot import SnapshotResult

    async def mismatching(source: Any, dest: Path) -> SnapshotResult:
        return SnapshotResult({}, ("users",))

    monkeypatch.setattr(module, "take_snapshot", mismatching)
    sink = FakeAlertSink()

    outcome = run(run_backup(seeded_db.backend, root=tmp_path, today=TODAY, sink=sink))

    assert not outcome.ok
    assert sink.alerts[0].title == "백업 실패" and "users" in sink.alerts[0].detail


def test_findings_alert_and_previous_manifest(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    yesterday = TODAY - timedelta(days=1)
    daily = tmp_path / "daily"
    daily.mkdir(parents=True)
    # 어제 manifest: 이미지 없는 단어 0개 → 오늘 4개 (늘어난 폭 4, 기준 이하)
    (daily / f"leemisut-{yesterday:%y%m%d}.manifest.json").write_text(
        json.dumps({"missing_images": 0}), encoding="utf-8")
    run(seeded_db.add_reward(101, -100, 0))  # 포인트 음수
    sink = FakeAlertSink()

    outcome = run(run_backup(seeded_db.backend, root=tmp_path, today=TODAY, sink=sink))

    assert outcome.ok
    assert [f.code for f in outcome.findings] == ["negative_points"]
    assert [(a.level, a.title) for a in sink.alerts] == [("medium", "데이터 점검: 1건")]
    assert "음수" in sink.alerts[0].detail


def test_unchanged_findings_not_realerted(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    yesterday = TODAY - timedelta(days=1)
    daily = tmp_path / "daily"
    daily.mkdir(parents=True)
    run(seeded_db.add_reward(101, -100, 0))  # 음수 포인트 1명 (어제도 1명)
    (daily / f"leemisut-{yesterday:%y%m%d}.manifest.json").write_text(json.dumps({
        "missing_images": 4,
        "findings": [{"code": "negative_points", "message": "x", "count": 1}],
    }), encoding="utf-8")
    sink = FakeAlertSink()

    outcome = run(run_backup(seeded_db.backend, root=tmp_path, today=TODAY, sink=sink))

    assert [f.code for f in outcome.findings] == ["negative_points"]  # manifest 에는 남김
    assert sink.alerts == []  # 그대로인 이상은 다시 알리지 않음
    manifest = json.loads((daily / f"{NAME}.manifest.json").read_text(encoding="utf-8"))
    assert manifest["findings"][0]["code"] == "negative_points"


def test_unwritable_root_alerts(run: Any, tmp_path: Path, seeded_db: Any) -> None:
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x", encoding="utf-8")  # 같은 이름의 파일이 있어 폴더를 만들 수 없음
    sink = FakeAlertSink()

    outcome = run(run_backup(seeded_db.backend, root=blocker, today=TODAY, sink=sink))

    assert not outcome.ok
    assert sink.alerts[0].title == "백업 실패"


def test_main_without_secret_alerts(fake_alert_sink: FakeAlertSink) -> None:
    assert module.main() == 1
    assert [(a.level, a.title) for a in fake_alert_sink.alerts] == [("medium", "백업 실패")]
    assert "install.ps1" in fake_alert_sink.alerts[0].detail
    assert (backup_root() / "daily").is_dir() and (backup_root() / "monthly").is_dir()


def test_main_runs_backup(seeded_db: Any, run: Any, monkeypatch: pytest.MonkeyPatch,
                          fake_alert_sink: FakeAlertSink) -> None:
    class Wrapped:
        def __init__(self) -> None:
            self.inner = seeded_db.backend
            self.dialect = self.inner.dialect
            self.closed = False

        async def connect(self) -> None:
            return None

        async def close(self) -> None:
            self.closed = True

        async def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> list[Any]:
            return await self.inner.fetch_all(sql, params)

    wrapped = Wrapped()
    monkeypatch.setenv("KSLGUARD_READER_DSN", "postgresql://x")
    monkeypatch.setattr(module, "PostgresBackend", lambda dsn, **kw: wrapped)

    assert run(module.main_async()) == 0
    assert wrapped.closed
    assert list((backup_root() / "daily").glob("*.sqlite"))
    assert fake_alert_sink.alerts == []


def test_today_name_uses_given_date(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    outcome = run(run_backup(seeded_db.backend, root=tmp_path, today=date(2026, 12, 1),
                             sink=FakeAlertSink()))
    assert outcome.path is not None and outcome.path.name == "leemisut-261201.sqlite"
