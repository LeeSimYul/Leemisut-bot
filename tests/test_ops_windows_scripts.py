"""ops/windows/*.ps1 - 설치 스크립트가 약속을 지키는지 (문법은 Windows PowerShell 5.1 파서로 확인)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from ops import secret_store

WINDOWS_DIR = Path(__file__).resolve().parents[1] / "ops" / "windows"
SCRIPTS = ("install.ps1", "uninstall.ps1")
UTF8_BOM = b"\xef\xbb\xbf"
POWERSHELL = shutil.which("powershell.exe")


def script_text(name: str) -> str:
    return (WINDOWS_DIR / name).read_text(encoding="utf-8-sig")


@pytest.mark.parametrize("name", SCRIPTS)
def test_saved_with_utf8_bom(name: str) -> None:
    # PowerShell 5.1 은 BOM 없는 .ps1 을 ANSI(CP949)로 읽어 한글 안내가 깨집니다
    assert (WINDOWS_DIR / name).read_bytes().startswith(UTF8_BOM)


@pytest.mark.skipif(POWERSHELL is None, reason="Windows PowerShell 이 없는 환경")
@pytest.mark.parametrize("name", SCRIPTS)
def test_parses_without_errors(name: str) -> None:
    path = WINDOWS_DIR / name
    command = (
        "$errs = $null; "
        f"[void][Management.Automation.Language.Parser]::ParseFile('{path}', [ref]$null, [ref]$errs); "
        "$errs.Count; $errs | ForEach-Object { $_.Message }"
    )
    result = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", command],
                            capture_output=True, text=True, timeout=60)
    assert result.stdout.strip().splitlines()[0] == "0", result.stdout + result.stderr


@pytest.mark.skipif(POWERSHELL is None, reason="Windows PowerShell 이 없는 환경")
def test_install_check_only_builds_valid_tasks_and_changes_nothing(tmp_path: Path) -> None:
    guard, backups = tmp_path / "guard", tmp_path / "backups"
    result = subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(WINDOWS_DIR / "install.ps1"), "-CheckOnly",
         "-GuardDir", str(guard), "-BackupRoot", str(backups)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not guard.exists() and not backups.exists()


def test_install_secret_matches_secret_store() -> None:
    body = script_text("install.ps1")
    assert f"'{secret_store.ENTROPY.decode('ascii')}'" in body
    assert "'CurrentUser'" in body
    assert Path(secret_store.SECRET_FILE).name in body


def test_install_checks_reader_before_registering_tasks() -> None:
    body = script_text("install.ps1")
    assert body.index("check-reader") < body.index("Register-ScheduledTask")


def test_install_tasks_run_hidden_as_limited_user() -> None:
    body = script_text("install.ps1")
    for task in ("Backup", "Watch", "RestoreDrill"):
        assert f"'{task}'" in body
    assert "pythonw.exe" in body
    assert "<LogonType>InteractiveToken</LogonType>" in body
    assert "<RunLevel>LeastPrivilege</RunLevel>" in body


def test_uninstall_keeps_backups_and_secret() -> None:
    body = script_text("uninstall.ps1")
    assert "Unregister-ScheduledTask" in body
    assert "Remove-Item" not in body
