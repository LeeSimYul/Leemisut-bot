"""
읽기 전용 DB 계정 주소(DSN)를 꺼냅니다.

- install.ps1 이 사용자가 붙여 넣은 주소를 DPAPI(CurrentUser)로 잠가 secret\\reader-dsn.bin 에 둡니다.
- 이 PC 의 이 사용자 계정만 풀 수 있습니다. 주소는 화면이나 기록에 절대 출력하지 않습니다.
- 개발할 때만 환경 변수 KSLGUARD_READER_DSN 으로 덮어쓸 수 있습니다.
"""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from ops.paths import guard_dir

SECRET_FILE = "secret/reader-dsn.bin"
ENTROPY = b"KslGuard-reader-v1"
READER_DSN_ENV = "KSLGUARD_READER_DSN"
CRYPTPROTECT_UI_FORBIDDEN = 0x01  # 사용자에게 창을 띄우지 않음 (예약 작업용)
FIX_HINT = "ops\\windows\\install.ps1 을 다시 실행해 읽기 계정 주소를 저장해 주세요."


class ReaderSecretMissing(RuntimeError):
    """읽기 계정 주소를 찾거나 풀 수 없습니다."""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def secret_path() -> Path:
    return guard_dir() / SECRET_FILE


def _blob(data: bytes) -> tuple[_DataBlob, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer  # buffer 를 함께 돌려줘야 호출이 끝날 때까지 메모리가 살아 있습니다


def _dpapi(function_name: str, data: bytes) -> bytes:
    """crypt32 의 CryptProtectData / CryptUnprotectData 를 같은 모양으로 부릅니다."""
    if sys.platform != "win32":
        raise ReaderSecretMissing("DPAPI 는 Windows 에서만 쓸 수 있습니다. " + FIX_HINT)
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    data_in, _keep_data = _blob(data)
    entropy, _keep_entropy = _blob(ENTROPY)
    data_out = _DataBlob()
    succeeded = getattr(crypt32, function_name)(
        ctypes.byref(data_in), None, ctypes.byref(entropy), None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(data_out),
    )
    if not succeeded:
        raise ctypes.WinError()
    try:
        return ctypes.string_at(data_out.pbData, data_out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(data_out.pbData, ctypes.c_void_p))


def protect_for_tests(data: bytes) -> bytes:
    """시험 전용: install.ps1 과 같은 방식(CurrentUser + ENTROPY)으로 잠급니다."""
    return _dpapi("CryptProtectData", data)


def load_reader_dsn() -> str:
    override = os.environ.get(READER_DSN_ENV, "").strip()
    if override:
        return override

    path = secret_path()
    if not path.is_file():
        raise ReaderSecretMissing(f"읽기 계정 주소 파일이 없습니다 ({path}). " + FIX_HINT)
    try:
        return _dpapi("CryptUnprotectData", path.read_bytes()).decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        # 다른 사용자 계정으로 잠갔거나 파일이 망가졌습니다. 원인 종류만 남기고 내용은 남기지 않습니다.
        raise ReaderSecretMissing(
            f"읽기 계정 주소를 풀지 못했습니다 ({type(exc).__name__}). " + FIX_HINT
        ) from None
