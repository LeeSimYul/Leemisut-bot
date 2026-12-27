"""
감시 (예약 작업, 5분마다).

- 봇 하트비트가 12분 넘게 없으면 높음 '소식이 끊겼어요' (6시간마다 다시). 다시 오면 주의 '다시 살아났어요'.
- 읽기 계정으로 DB 에 12분 안에 2번 연속 못 붙으면 높음 'Supabase 접속 실패' (잠깐 끊김으로는 울리지 않음).
  집 PC 자체가 인터넷에 못 붙은 때(discord.com 도 안 됨)는 DB 실패로 세지 않습니다.
- 하트비트 줄이 아직 없으면 주의 '아직 하트비트가 없어요' (24시간에 한 번, 새 봇 배포 전 설치용).
- 백업이 36시간 넘게 없거나, 복원 연습이 40일 넘게 없거나 실패면 주의 알림 (24시간에 한 번).

하트비트 나이는 DB 시계(now())로 잽니다. PC 시계가 틀려도 잘못 울리지 않습니다.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import socket
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from database import KST, PostgresBackend
from ops.alerts import Alert, default_sink
from ops.paths import backup_root, guard_dir
from ops.retention import DAILY_DIR
from ops.secret_store import ReaderSecretMissing, load_reader_dsn

log = logging.getLogger(__name__)

STALE_AFTER = timedelta(minutes=12)  # 봇은 5분마다 적습니다. 두 번 연속 놓쳤을 때만 알립니다
DB_FAIL_THRESHOLD = 2
DB_FAIL_WINDOW = timedelta(minutes=12)  # 5분 감시 2번 + 여유. 이보다 떨어진 실패는 연속이 아님
INTERNET_PROBE = ("discord.com", 443)
INTERNET_PROBE_TIMEOUT = 5
REALERT_HIGH = timedelta(hours=6)
REALERT_MEDIUM = timedelta(hours=24)
BACKUP_MAX_AGE = timedelta(hours=36)
DRILL_MAX_AGE = timedelta(days=40)

STATE_FILE = "state.json"
DRILL_FILE = "drill-result.json"
MANIFEST_PATTERN = re.compile(r"^leemisut-\d{6}\.manifest\.json$")
HEALTH_SQL = "SELECT last_beat, now() AS db_now FROM bot_health WHERE id = 1"


@dataclass(frozen=True)
class Observation:
    db_ok: bool
    db_now: datetime | None
    last_beat: datetime | None
    has_health_row: bool
    newest_backup_at: datetime | None
    last_drill_at: datetime | None
    drill_ok: bool | None
    db_error: str | None = None  # 접속 실패 때 오류 종류 이름만 (주소 · 비밀번호 없음)
    pc_offline: bool = False  # 집 PC 자체가 인터넷에 못 붙음 (DB 탓이 아님)


@dataclass(frozen=True)
class WatchState:
    db_failures: int = 0
    down_since: str | None = None  # 끊기기 전 마지막 하트비트 (ISO)
    last_alert: Mapping[str, str] = field(default_factory=dict)  # 종류 → 마지막으로 알린 시각 (ISO)
    last_db_failure: str | None = None  # 마지막 DB 접속 실패 시각 (ISO). 연속인지 가르는 데 씁니다


def _minutes(delta: timedelta) -> int:
    return int(delta.total_seconds() // 60)


class _Collector:
    """evaluate 안에서 쓰는 도우미: 재알림 간격을 지키며 알림을 모읍니다."""

    def __init__(self, last_alert: Mapping[str, str], now: datetime) -> None:
        self.last = dict(last_alert)
        self.now = now
        self.alerts: list[Alert] = []

    def fire(self, kind: str, alert: Alert, interval: timedelta) -> None:
        previous = self.last.get(kind)
        if previous is not None:
            try:
                if self.now - datetime.fromisoformat(previous) < interval:
                    return
            except (ValueError, TypeError):
                pass  # 깨진 시각이면 다시 알립니다
        self.alerts.append(alert)
        self.last[kind] = self.now.isoformat()

    def clear(self, kind: str) -> None:
        self.last.pop(kind, None)


def _check_heartbeat(obs: Observation, down_since: str | None, out: _Collector) -> str | None:
    """하트비트 판정. 새 down_since 를 돌려줍니다."""
    if not obs.has_health_row or obs.last_beat is None or obs.db_now is None:
        out.fire("no_row", Alert("medium", "아직 하트비트가 없어요", "새 버전 배포 전이면 정상이에요"),
                 REALERT_MEDIUM)
        return down_since
    out.clear("no_row")

    age = obs.db_now - obs.last_beat
    if age > STALE_AFTER:
        beat_kst = obs.last_beat.astimezone(KST).strftime("%H:%M")
        out.fire("stale", Alert("high", "소식이 끊겼어요",
                                f"마지막 소식 {beat_kst} KST ({_minutes(age)}분 전)"), REALERT_HIGH)
        return down_since or obs.last_beat.isoformat()

    if down_since is not None:
        try:
            outage = _minutes(obs.last_beat - datetime.fromisoformat(down_since))
        except (ValueError, TypeError):
            outage = 0
        out.alerts.append(Alert("medium", "다시 살아났어요", f"끊긴 시간 {outage}분"))
        out.clear("stale")
    return None


def _check_backup_and_drill(obs: Observation, now: datetime, out: _Collector) -> None:
    if obs.newest_backup_at is None or now - obs.newest_backup_at > BACKUP_MAX_AGE:
        detail = ("아직 백업이 한 번도 없어요." if obs.newest_backup_at is None else
                  f"마지막 백업 {obs.newest_backup_at.astimezone(KST):%m-%d %H:%M} KST")
        out.fire("backup", Alert("medium", "백업이 하루 넘게 없어요", detail), REALERT_MEDIUM)
    else:
        out.clear("backup")

    stale_drill = obs.last_drill_at is None or now - obs.last_drill_at > DRILL_MAX_AGE
    if stale_drill or obs.drill_ok is False:
        detail = ("복원 연습 기록이 없어요." if obs.last_drill_at is None else
                  f"마지막 연습 {obs.last_drill_at.astimezone(KST):%m-%d} · "
                  f"{'성공' if obs.drill_ok else '실패'}")
        out.fire("drill", Alert("medium", "복원 연습이 오래됐거나 실패했어요", detail), REALERT_MEDIUM)
    else:
        out.clear("drill")


def evaluate(state: WatchState, obs: Observation, now: datetime) -> tuple[WatchState, list[Alert]]:
    out = _Collector(state.last_alert, now)
    db_failures = state.db_failures
    down_since = state.down_since
    last_failure = state.last_db_failure

    if obs.db_ok:
        db_failures, last_failure = 0, None
        out.clear("db")
        down_since = _check_heartbeat(obs, down_since, out)
    elif obs.pc_offline:
        # 집 인터넷이 끊긴 것이라 DB 실패로 세지 않습니다 (알림도 어차피 나가지 못합니다)
        log.warning("집 PC 가 인터넷에 연결되지 않아 이번 감시는 건너뜁니다")
    else:
        # 절전 · 재부팅 앞뒤처럼 멀리 떨어진 실패는 '연속'으로 치지 않습니다
        consecutive = _within(last_failure, now, DB_FAIL_WINDOW)
        db_failures = db_failures + 1 if consecutive else 1
        last_failure = now.isoformat()
        if db_failures >= DB_FAIL_THRESHOLD:  # 하트비트는 못 읽었으므로 판정하지 않습니다
            out.fire("db", Alert("high", "Supabase 접속 실패", obs.db_error or "알 수 없는 오류"),
                     REALERT_HIGH)

    _check_backup_and_drill(obs, now, out)
    return WatchState(db_failures, down_since, out.last, last_failure), out.alerts


def _within(previous: str | None, now: datetime, window: timedelta) -> bool:
    if previous is None:
        return False
    try:
        return timedelta(0) <= now - datetime.fromisoformat(previous) <= window
    except (ValueError, TypeError):
        return False


# ── 상태 파일 ───────────────────────────────────────────────────
def load_state(path: Path) -> WatchState:
    if not path.exists():
        return WatchState()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        failures, down, last = data["db_failures"], data.get("down_since"), data.get("last_alert", {})
        last_failure = data.get("last_db_failure")  # 예전 상태 파일에는 없습니다
        if not isinstance(failures, int) or not isinstance(last, dict):
            raise ValueError("잘못된 형식")
        if any(v is not None and not isinstance(v, str) for v in (down, last_failure)):
            raise ValueError("잘못된 시각")
        return WatchState(failures, down, {str(k): str(v) for k, v in last.items()}, last_failure)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        log.warning("감시 상태 파일이 깨져 새로 시작합니다 (%s)", type(exc).__name__)
        return WatchState()


def save_state(path: Path, state: WatchState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps({
        "db_failures": state.db_failures,
        "down_since": state.down_since,
        "last_db_failure": state.last_db_failure,
        "last_alert": dict(state.last_alert),
    }, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)


# ── 관찰 ────────────────────────────────────────────────────────
def _aware(text: Any) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    return value if value.utcoffset() is not None else None


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def newest_backup_at(root: Path) -> datetime | None:
    """가장 최근(이름 기준) 읽을 수 있는 manifest 의 created_at. 검증을 통과한 백업만 manifest 가 있습니다."""
    daily = root / DAILY_DIR
    if not daily.is_dir():
        return None
    for path in sorted(daily.glob("leemisut-*.manifest.json"), reverse=True):
        if MANIFEST_PATTERN.match(path.name):
            created = _aware(_read_json(path).get("created_at"))
            if created is not None:
                return created
    return None


def read_drill_result(folder: Path) -> tuple[datetime | None, bool | None]:
    data = _read_json(folder / DRILL_FILE)
    ok = data.get("ok")
    return _aware(data.get("at")), ok if isinstance(ok, bool) else None


@dataclass(frozen=True)
class DbReading:
    ok: bool
    db_now: datetime | None = None
    last_beat: datetime | None = None
    has_row: bool = False
    error: str | None = None  # 오류 종류 이름만 (주소 · 비밀번호 없음)
    pc_offline: bool = False


def internet_reachable() -> bool:
    """집 PC 가 인터넷에 붙어 있는지 (DNS 와 바깥 연결을 함께 확인)."""
    try:
        with socket.create_connection(INTERNET_PROBE, timeout=INTERNET_PROBE_TIMEOUT):
            return True
    except OSError:
        return False


def _error_name(exc: BaseException) -> str:
    # PostgresBackend 는 접속 실패를 RuntimeError 로 감쌉니다. 진짜 원인의 종류를 보여 줍니다.
    return type(exc.__cause__ or exc).__name__


async def _observe_db() -> DbReading:
    try:
        dsn = load_reader_dsn()
    except ReaderSecretMissing:
        return DbReading(ok=False, error="ReaderSecretMissing (install.ps1 다시 실행)")
    backend = PostgresBackend(dsn, min_size=1, max_size=1)
    try:
        await backend.connect()
        row = await backend.fetch_one(HEALTH_SQL)
    except Exception as exc:  # 종류 이름만 남깁니다
        return DbReading(ok=False, error=_error_name(exc), pc_offline=not internet_reachable())
    finally:
        await backend.close()
    if row is None:
        return DbReading(ok=True)
    return DbReading(ok=True, db_now=row["db_now"], last_beat=row["last_beat"], has_row=True)


async def main_async() -> int:
    state_path = guard_dir() / STATE_FILE
    state = load_state(state_path)
    reading = await _observe_db()
    drill_at, drill_ok = read_drill_result(guard_dir())
    observation = Observation(
        db_ok=reading.ok, db_now=reading.db_now, last_beat=reading.last_beat,
        has_health_row=reading.has_row,
        newest_backup_at=newest_backup_at(backup_root()),
        last_drill_at=drill_at, drill_ok=drill_ok, db_error=reading.error,
        pc_offline=reading.pc_offline,
    )
    new_state, alerts = evaluate(state, observation, datetime.now(timezone.utc))
    sink = default_sink()
    for alert in alerts:
        sink.emit(alert)
    save_state(state_path, new_state)
    return 0 if reading.ok else 1


def main() -> int:
    return asyncio.run(main_async())
