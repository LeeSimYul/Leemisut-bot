"""ops/restore_drill.py - 최신 백업의 사본을 봇과 같은 방식으로 열어 읽기 · 쓰기를 해 봅니다. 원본은 건드리지 않습니다."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from database import KST
from ops import restore_drill as module
from ops.backup import run_backup
from ops.paths import backup_root, guard_dir
from ops.restore_drill import DRILL_USER_ID, run_drill

TODAY = datetime.now(KST).date()


class Sink:
    def __init__(self) -> None:
        self.alerts: list[Any] = []

    def emit(self, alert: Any) -> None:
        self.alerts.append(alert)


def make_backup(seeded_db: Any, run: Any, root: Path) -> Path:
    # 오답노트 한 줄을 넣어 get_user_wrong_words 확인도 돌게 합니다
    run(seeded_db.backend.execute(
        "INSERT INTO user_quiz_notes (user_id, word_id, wrong_count, is_mastered, last_wrong_at) "
        "VALUES (101, 1, 2, 0, '2026-12-12T00:00:00+00:00')"))
    outcome = run(run_backup(seeded_db.backend, root=root, today=TODAY, sink=Sink()))
    assert outcome.ok and outcome.path is not None
    return outcome.path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_drill_user_cannot_be_a_discord_id() -> None:
    assert DRILL_USER_ID == 1


def test_drill_ok(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    backup = make_backup(seeded_db, run, tmp_path / "root")

    result = run(run_drill(tmp_path / "root", tmp_path / "work", today=TODAY))

    assert result.ok, result
    assert result.error is None
    assert result.backup == backup.name
    assert result.checks and all(result.checks.values())
    assert {"hashes", "user_count", "word_search", "sentence_count", "wrong_words",
            "claim_daily", "quiz_log", "sentence_submission"} <= set(result.checks)
    assert datetime.fromisoformat(result.at).utcoffset() is not None


def test_drill_never_touches_backup(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    backup = make_backup(seeded_db, run, tmp_path / "root")
    before = sha256(backup)
    run(run_drill(tmp_path / "root", tmp_path / "work", today=TODAY))
    assert sha256(backup) == before


def test_drill_corrupt_file(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    backup = make_backup(seeded_db, run, tmp_path / "root")
    data = bytearray(backup.read_bytes())
    data[:100] = b"\xff" * 100
    backup.write_bytes(bytes(data))

    result = run(run_drill(tmp_path / "root", tmp_path / "work", today=TODAY))

    assert not result.ok
    assert result.error


def test_drill_hash_mismatch(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    backup = make_backup(seeded_db, run, tmp_path / "root")
    manifest_path = backup.with_name(backup.name.replace(".sqlite", ".manifest.json"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["tables"]["users"]["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    result = run(run_drill(tmp_path / "root", tmp_path / "work", today=TODAY))

    assert not result.ok
    assert result.checks["hashes"] is False
    assert "hashes" in (result.error or "")


def test_drill_no_backup(run: Any, tmp_path: Path) -> None:
    result = run(run_drill(tmp_path / "empty", tmp_path / "work", today=TODAY))
    assert not result.ok
    assert result.error == "백업 없음"
    assert result.backup is None


def test_drill_leaves_no_copy(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    make_backup(seeded_db, run, tmp_path / "root")
    work = tmp_path / "work"
    run(run_drill(tmp_path / "root", work, today=TODAY))
    assert list(work.iterdir()) == []


def test_drill_leaves_no_copy_on_failure(seeded_db: Any, run: Any, tmp_path: Path) -> None:
    backup = make_backup(seeded_db, run, tmp_path / "root")
    backup.write_bytes(b"\x00" * 4096)
    work = tmp_path / "work"
    run(run_drill(tmp_path / "root", work, today=TODAY))
    assert list(work.iterdir()) == []


def test_main_failure_writes_result_and_alerts(run: Any, fake_alert_sink: Any) -> None:
    assert run(module.main_async()) == 1
    data = json.loads((guard_dir() / "drill-result.json").read_text(encoding="utf-8"))
    assert data["ok"] is False and data["error"] == "백업 없음"
    assert [(a.level, a.title) for a in fake_alert_sink.alerts] == [
        ("medium", "복원 연습이 오래됐거나 실패했어요")]


def test_main_success_no_alert(seeded_db: Any, run: Any, fake_alert_sink: Any) -> None:
    make_backup(seeded_db, run, backup_root())
    assert run(module.main_async()) == 0
    data = json.loads((guard_dir() / "drill-result.json").read_text(encoding="utf-8"))
    assert data["ok"] is True
    assert fake_alert_sink.alerts == []


def test_main_never_connects_to_supabase(monkeypatch: pytest.MonkeyPatch, run: Any) -> None:
    monkeypatch.setenv("KSLGUARD_READER_DSN", "postgresql://should-not-be-used")
    assert not hasattr(module, "PostgresBackend")
    assert not hasattr(module, "load_reader_dsn")
    run(module.main_async())
