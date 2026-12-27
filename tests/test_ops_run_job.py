"""ops/run_job.py - 예약 작업 입구. 작업 이름으로 모듈의 main() 을 부릅니다."""
from __future__ import annotations

import os
import subprocess
import sys
import types
from pathlib import Path
from typing import Any

import pytest

from ops import run_job

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_unknown_job_returns_usage(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_job.main(["nope"]) == 2
    assert "backup" in capsys.readouterr().out


def test_missing_job_returns_usage() -> None:
    assert run_job.main([]) == 2


def test_alert_test_sends_one_medium_alert(fake_alert_sink: Any) -> None:
    assert run_job.main(["alert-test"]) == 0
    assert [(a.level, a.title) for a in fake_alert_sink.alerts] == [("medium", "알림 시험")]


@pytest.mark.parametrize(("job", "module_name"), [
    ("backup", "ops.backup"),
    ("watch", "ops.watch"),
    ("drill", "ops.restore_drill"),
    ("check-reader", "ops.check_reader"),
])
def test_job_calls_module_main(monkeypatch: pytest.MonkeyPatch, job: str, module_name: str) -> None:
    imported: list[str] = []

    def fake_import(name: str) -> types.SimpleNamespace:
        imported.append(name)
        return types.SimpleNamespace(main=lambda: 7)

    monkeypatch.setattr(run_job.importlib, "import_module", fake_import)
    assert run_job.main([job]) == 7
    assert imported == [module_name]


def test_job_crash_returns_1(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> int:
        raise RuntimeError("뜻밖의 오류")

    monkeypatch.setattr(run_job.importlib, "import_module",
                        lambda name: types.SimpleNamespace(main=boom))
    assert run_job.main(["watch"]) == 1


def test_folder_options_reach_the_job(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from ops.paths import backup_root, guard_dir
    seen: dict[str, Path] = {}

    def job_main() -> int:
        seen["guard"], seen["backup"] = guard_dir(), backup_root()
        return 0

    monkeypatch.setattr(run_job.importlib, "import_module",
                        lambda name: types.SimpleNamespace(main=job_main))
    guard, backups = tmp_path / "g", tmp_path / "b"
    assert run_job.main(["backup", "--guard-dir", str(guard), "--backup-root", str(backups)]) == 0
    assert seen == {"guard": guard, "backup": backups}
    assert (guard / "logs" / "backup.log").exists()  # 기록도 지정한 폴더에


@pytest.mark.parametrize("argv", [
    ["watch", "--guard-dir"],
    ["watch", "--nope", "x"],
    ["--guard-dir", "x"],
    ["watch", "backup"],
])
def test_bad_options_return_usage(argv: list[str]) -> None:
    assert run_job.main(argv) == 2


def test_runs_from_any_working_directory(tmp_path: Path) -> None:
    env = {**os.environ, "KSLGUARD_DIR": str(tmp_path / "guard"), "PYTHONUTF8": "1"}
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "ops" / "run_job.py"), "nope"],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert result.returncode == 2, result.stderr
    assert "backup" in result.stdout
