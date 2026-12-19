"""
utils/runtime.py
조교 이미숫 - 운영 안전장치 도우미 (Sprint 4 · 안전망)

  - env_flag            : .env 의 켜기/끄기 값(1 · true · yes · on)을 읽습니다.
  - database_config_error : 운영 DB 필수화(REQUIRE_DATABASE_URL) 검사
  - read_git_version    : 지금 돌고 있는 코드의 git 커밋(짧은 SHA)을 읽습니다. (git 명령 없이)
  - send_alert          : 관리 채널 웹훅(ALERT_WEBHOOK_URL)으로 운영 알림을 보냅니다.
  - ping_healthcheck    : 바깥 감시 서비스(HEALTHCHECK_URL)에 '살아 있음' 신호를 보냅니다.
  - seconds_since · format_duration · heartbeat_is_stale : /상태 화면에 쓰는 시간 계산

알림 · 핑은 실패해도 봇 동작을 멈추지 않습니다. (경고 로그만 남깁니다)
디스코드 · DB 와 상관없는 순수 함수가 대부분이라 tests/ 에서 그대로 시험합니다.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path

import aiohttp

log = logging.getLogger(__name__)

# ── .env 키 ─────────────────────────────────────────────────────
REQUIRE_DATABASE_URL_ENV = "REQUIRE_DATABASE_URL"  # 1 이면 DATABASE_URL 없이 시작하지 않습니다
SEED_MOCK_WORDS_ENV = "SEED_MOCK_WORDS"            # 1 이면 빈 DB 에 테스트용 더미 단어를 넣습니다
SYNC_COMMANDS_ENV = "SYNC_COMMANDS"                # 0 이면 켤 때 슬래시 명령어를 동기화하지 않습니다
ALERT_WEBHOOK_URL_ENV = "ALERT_WEBHOOK_URL"        # 관리 채널 디스코드 웹훅 주소
HEALTHCHECK_URL_ENV = "HEALTHCHECK_URL"            # 바깥 감시 서비스(데드맨 스위치) 핑 주소
BOT_VERSION_ENV = "BOT_VERSION"                    # git 정보를 읽을 수 없을 때 쓸 버전 이름

_TRUE_WORDS = frozenset({"1", "true", "yes", "on", "y"})
_FALSE_WORDS = frozenset({"0", "false", "no", "off", "n"})

HTTP_TIMEOUT = 10.0          # 초 - 알림 · 핑 한 번에 기다리는 최대 시간

# ── 헬스비트 ───────────────────────────────────────────────────
HEARTBEAT_MINUTES = 5                                   # bot_health 갱신 · 바깥 감시 핑 간격
HEARTBEAT_STALE_SECONDS = HEARTBEAT_MINUTES * 60 * 2 + 60  # 이보다 오래되면 '멈춤 의심' (2번 놓침 + 여유 1분)
ALERT_MAX_LENGTH = 1900      # 디스코드 메시지 2,000자 제한 안쪽으로 자릅니다


def env_flag(name: str, default: bool = False, env: Mapping[str, str] | None = None) -> bool:
    """
    켜기/끄기 값을 읽습니다. 비어 있거나 알아볼 수 없는 값이면 default 를 씁니다.
    (알아볼 수 없는 값은 경고를 남깁니다 - 오타로 안전장치가 조용히 꺼지는 일을 알리기 위해)
    """
    source = os.environ if env is None else env
    raw = (source.get(name) or "").strip().lower()
    if not raw:
        return default
    if raw in _TRUE_WORDS:
        return True
    if raw in _FALSE_WORDS:
        return False
    log.warning("%s 값 %r 을(를) 알아보지 못해 기본값(%s)을 씁니다.", name, raw, default)
    return default


def database_config_error(env: Mapping[str, str] | None = None) -> str | None:
    """
    운영 DB 필수화 검사. 문제가 있으면 사람이 읽을 안내 문구를, 없으면 None 을 돌려줍니다.

    REQUIRE_DATABASE_URL=1 인데 DATABASE_URL 이 비어 있으면 시작을 거부해야 합니다.
    그대로 켜지면 로컬 SQLite 로 조용히 넘어가, 유저에게는 포인트 · 출석이 초기화된 것처럼
    보이고 운영 데이터가 둘로 갈라집니다.
    """
    source = os.environ if env is None else env
    if not env_flag(REQUIRE_DATABASE_URL_ENV, env=source):
        return None
    if (source.get("DATABASE_URL") or "").strip():
        return None
    return (
        "❌ REQUIRE_DATABASE_URL=1 인데 .env 에 DATABASE_URL 이 없습니다. "
        "로컬 SQLite 로 켜지면 운영 데이터가 둘로 갈라지므로 시작하지 않습니다. "
        "일부러 로컬 SQLite 로 켜려면 REQUIRE_DATABASE_URL=0 으로 바꿔 주세요."
    )


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _resolve_git_dir(repo_dir: Path) -> Path | None:
    """보통은 repo/.git 폴더이고, worktree 등에서는 'gitdir: 경로' 가 적힌 파일입니다."""
    dot_git = repo_dir / ".git"
    if dot_git.is_dir():
        return dot_git
    if dot_git.is_file():
        text = _read_text(dot_git)
        if text.startswith("gitdir:"):
            target = Path(text.split(":", 1)[1].strip())
            return target if target.is_absolute() else (repo_dir / target).resolve()
    return None


def read_git_version(repo_dir: str | Path, env: Mapping[str, str] | None = None) -> str:
    """
    지금 코드의 git 커밋을 짧은 SHA(7자리)로 돌려줍니다. 예: 'ebcb831'

    git 명령을 부르지 않고 .git 폴더의 파일을 직접 읽습니다. (서비스 계정에 git 설정이 없거나
    'dubious ownership' 경고로 git 이 실패해도 버전을 알 수 있게)
    읽을 수 없으면 .env 의 BOT_VERSION, 그것도 없으면 'unknown' 입니다.
    """
    source = os.environ if env is None else env
    fallback = (source.get(BOT_VERSION_ENV) or "").strip() or "unknown"

    git_dir = _resolve_git_dir(Path(repo_dir))
    if git_dir is None:
        return fallback

    head = _read_text(git_dir / "HEAD")
    if not head:
        return fallback
    if not head.startswith("ref:"):
        return head[:7]  # 특정 커밋을 직접 체크아웃한 상태 (롤백 중 등)

    ref = head.split(":", 1)[1].strip()
    sha = _read_text(git_dir / ref)
    if not sha:
        # 오래된 브랜치 정보는 packed-refs 한 파일에 모여 있을 수 있습니다.
        for line in _read_text(git_dir / "packed-refs").splitlines():
            parts = line.strip().split(" ", 1)
            if len(parts) == 2 and parts[1] == ref:
                sha = parts[0]
                break
    return sha[:7] if sha else fallback


def clip_alert(text: str, limit: int = ALERT_MAX_LENGTH) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


async def send_alert(
    text: str,
    *,
    url: str | None = None,
    session: aiohttp.ClientSession | None = None,
) -> bool:
    """
    관리 채널 웹훅으로 알림을 보냅니다. 성공하면 True.

    - 웹훅 주소가 없으면 아무것도 하지 않고 False 를 돌려줍니다. (로그에는 그대로 남습니다)
    - 멘션은 모두 막습니다. (@everyone 이 섞여도 알림이 가지 않게)
    - 실패해도 예외를 올리지 않습니다. 알림 때문에 봇이 멈추면 안 됩니다.
    """
    target = (url if url is not None else os.getenv(ALERT_WEBHOOK_URL_ENV, "")).strip()
    if not target:
        return False
    payload = {
        "content": clip_alert(text),
        "username": "이미숫 상태 알림",
        "allowed_mentions": {"parse": []},
    }
    owns_session = session is None
    client = session or aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=HTTP_TIMEOUT))
    try:
        async with client.post(target, json=payload) as response:
            if response.status >= 400:
                log.warning("운영 알림 웹훅이 거절했습니다 (HTTP %s).", response.status)
                return False
            return True
    except Exception as exc:  # 네트워크 · 주소 오류 등
        log.warning("운영 알림을 보내지 못했습니다: %s", type(exc).__name__)
        return False
    finally:
        if owns_session:
            await client.close()


async def ping_healthcheck(
    *,
    url: str | None = None,
    session: aiohttp.ClientSession | None = None,
) -> bool:
    """
    바깥 감시 서비스(예: healthchecks.io · Uptime Kuma 의 Push 주소)에 살아 있음 신호를 보냅니다.

    봇이 완전히 멈추면 이 핑이 끊기고, 감시 서비스가 정해 둔 시간 뒤에 메일 · 디스코드로
    알려 줍니다. (봇이 죽으면 봇 스스로는 알릴 수 없으므로 바깥 감시가 꼭 필요합니다)
    주소가 없으면 False. 실패해도 예외를 올리지 않습니다.
    """
    target = (url if url is not None else os.getenv(HEALTHCHECK_URL_ENV, "")).strip()
    if not target:
        return False
    owns_session = session is None
    client = session or aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=HTTP_TIMEOUT))
    try:
        async with client.get(target) as response:
            if response.status >= 400:
                log.warning("헬스체크 핑이 거절되었습니다 (HTTP %s).", response.status)
                return False
            return True
    except Exception as exc:
        log.warning("헬스체크 핑을 보내지 못했습니다: %s", type(exc).__name__)
        return False
    finally:
        if owns_session:
            await client.close()


# ── /상태 화면용 시간 계산 ─────────────────────────────────────
def seconds_since(iso_text: str | None, now: datetime | None = None) -> float | None:
    """ISO 시각 문자열로부터 지금까지 몇 초가 지났는지. 읽을 수 없으면 None."""
    if not iso_text:
        return None
    try:
        then = datetime.fromisoformat(iso_text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)  # 시간대가 없으면 UTC 로 봅니다 (DB 는 UTC 로 저장)
    current = now or datetime.now(timezone.utc)
    return max(0.0, (current - then).total_seconds())


def format_duration(seconds: float | None) -> str:
    """초를 '3일 4시간' · '12분 5초' 처럼 큰 단위 두 개까지만 읽기 좋게 바꿉니다."""
    if seconds is None:
        return "알 수 없음"
    total = int(seconds)
    days, rest = divmod(total, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    parts = [(days, "일"), (hours, "시간"), (minutes, "분"), (secs, "초")]
    shown = [f"{value}{unit}" for value, unit in parts if value][:2]
    return " ".join(shown) if shown else "0초"


def heartbeat_is_stale(age_seconds: float | None) -> bool:
    """마지막 헬스비트가 너무 오래됐거나(멈춤 의심) 기록이 없으면 True."""
    return age_seconds is None or age_seconds > HEARTBEAT_STALE_SECONDS
